import struct, sys, os

FMT = {0:'PCM',1:'XMA',2:'ADPCM',3:'WMA'}

class Entry:
    pass

def parse(path):
    d = open(path,'rb').read()
    assert d[:4] == b'WBND', d[:4]
    ver, hver = struct.unpack_from('<II', d, 4)
    regions = [struct.unpack_from('<II', d, 12+8*i) for i in range(5)]
    bd = regions[0][0]
    flags, count = struct.unpack_from('<II', d, bd)
    name = d[bd+8:bd+8+64].split(b'\0')[0].decode('ascii','replace')
    meta_elem = struct.unpack_from('<I', d, bd+8+64)[0]
    name_elem, align = struct.unpack_from('<II', d, bd+8+64+4)
    compact_fmt = struct.unpack_from('<I', d, bd+8+64+12)[0]
    meta_off = regions[1][0]
    data_off = regions[4][0]
    names_off, names_len = regions[3]
    entries = []
    for i in range(count):
        o = meta_off + i*meta_elem
        fd, mfmt, poff, plen, lstart, ltotal = struct.unpack_from('<IIIIII', d, o)
        e = Entry()
        e.index = i
        e.dur = fd >> 4
        e.tag = mfmt & 3
        e.channels = (mfmt >> 2) & 7
        e.rate = (mfmt >> 5) & 0x3FFFF
        e.block = (mfmt >> 23) & 0xFF
        e.bits = (mfmt >> 31) & 1
        e.off = data_off + poff
        e.len = plen
        e.name = None
        if names_len:
            n = d[names_off + i*name_elem: names_off + (i+1)*name_elem]
            e.name = n.split(b'\0')[0].decode('ascii','replace')
        entries.append(e)
    return dict(ver=ver, hver=hver, flags=flags, name=name, count=count,
                meta_elem=meta_elem, align=align, entries=entries, data=d,
                has_names=bool(names_len))

def to_wav(e, data):
    raw = data[e.off:e.off+e.len]
    ch, sr = e.channels, e.rate
    if e.tag == 0:
        bps = 16 if e.bits else 8
        ba = ch*bps//8
        fmt = struct.pack('<HHIIHH', 1, ch, sr, sr*ba, ba, bps)
    elif e.tag == 2:
        # MS-ADPCM (XACT variant): block align = (val+22)*channels
        ba = (e.block + 22) * ch
        spb = (ba // ch - 6) * 2   # samples per block, 4-bit
        ext = struct.pack('<H', spb) + struct.pack('<H', 7) + struct.pack(
            '<14h', 256,0, 512,-256, 0,0, 192,64, 240,0, 460,-208, 392,-232)
        fmt = struct.pack('<HHIIHH', 2, ch, sr, sr*ba//spb if spb else sr*ba,
                          ba, 4) + struct.pack('<H', len(ext)) + ext
    else:
        return None, FMT.get(e.tag)
    chunks = b'fmt ' + struct.pack('<I', len(fmt)) + fmt
    if e.tag == 2:
        n = (len(raw)//ba)*spb
        chunks += b'fact' + struct.pack('<II', 4, n)
    chunks += b'data' + struct.pack('<I', len(raw)) + raw + (b'\0' if len(raw)&1 else b'')
    return b'RIFF' + struct.pack('<I', 4+len(chunks)) + b'WAVE' + chunks, FMT.get(e.tag)

if __name__ == '__main__':
    for p in sys.argv[1:]:
        b = parse(p)
        es = b['entries']
        tags = {}
        for e in es: tags[FMT.get(e.tag,e.tag)] = tags.get(FMT.get(e.tag,e.tag),0)+1
        print('%-24s v%d entries=%-4d names=%-5s fmt=%s' % (
            os.path.basename(p), b['ver'], b['count'], b['has_names'], tags))
        for e in es[:4]:
            print('    #%3d %s %dch %dHz block=%d bits=%d len=%d dur=%.2fs' % (
                e.index, FMT.get(e.tag), e.channels, e.rate, e.block, e.bits, e.len,
                e.dur/e.rate if e.rate else 0))
