import struct, sys, os

def u8(d,o):  return d[o]
def u16(d,o): return struct.unpack_from('<H', d, o)[0]
def u32(d,o): return struct.unpack_from('<I', d, o)[0]

def parse_sound(d, off, out, depth=0):
    """Return list of (waveBankIndex, trackIndex) referenced by a Sound."""
    if depth > 6: return
    flags = u8(d, off)
    complex_ = flags & 1
    has_rpc = (flags >> 1) & 7
    has_dsp = (flags >> 4) & 1
    p = off + 1
    p += 2   # category
    p += 1   # volume
    p += 2   # pitch
    p += 1   # priority
    p += 2   # filter / entry length
    if not complex_:
        track = u16(d, p); wb = u8(d, p+2)
        out.append((wb, track))
        return
    numclips = u8(d, p); p += 1
    if has_rpc:
        rpclen = u16(d, p)
        p += rpclen
    if has_dsp:
        dsplen = u16(d, p)
        p += dsplen
    for i in range(numclips):
        cp = p + i*9
        # byte volume, uint32 clipOffset, uint32 filterFlags
        clip_off = u32(d, cp+1)
        parse_clip(d, clip_off, out, depth+1)

def parse_clip(d, off, out, depth):
    if depth > 6: return
    numev = u8(d, off)
    p = off + 1
    for i in range(numev):
        ev_info = u32(d, p)
        ev_id = ev_info & 0x1F
        p += 4      # eventInfo
        p += 1      # randomOffset lo? -> actually uint16
        p += 1
        if ev_id == 1:      # PlayWave
            p += 1                       # flags
            p += 1                       # loopcount... layout: flags, loopcount(u16)
            p += 1
            p += 2                       # pan variation? -> panAngle/panArc
            p += 2
            track = u16(d, p); wb = u8(d, p+2)
            out.append((wb, track))
            p += 3
            p += 1                       # loopCount
            p += 2                       # variation? panning
        elif ev_id == 3:    # PlayWaveVariation
            p += 1; p += 2; p += 2; p += 2
            track = u16(d, p); wb = u8(d, p+2); p += 3
            p += 1; p += 2
            p += 2  # numTracks
            p += 2  # variation flags
            p += 4
            n = u16(d, p-8) if False else 0
            return   # give up on deep variation walk
        else:
            return
    return

def parse(path):
    d = open(path,'rb').read()
    assert d[:4] == b'SDBK'
    tool_ver, fmt_ver, crc = struct.unpack_from('<HHH', d, 4)
    plat = u8(d, 0x12)
    n_simple = u16(d, 0x13)
    n_complex = u16(d, 0x15)
    n_total = u16(d, 0x19)
    n_wb = u8(d, 0x1B)
    n_sounds = u16(d, 0x1C)
    name_tbl_len = u16(d, 0x1E)
    simple_off = u32(d, 0x22)
    complex_off = u32(d, 0x26)
    names_off = u32(d, 0x2A)
    var_off = u32(d, 0x32)
    wbname_off = u32(d, 0x3A)
    sounds_off = u32(d, 0x46)
    bank_name = d[0x4A:0x4A+64].split(b'\0')[0].decode('ascii','replace')

    wbnames = [d[wbname_off+64*i: wbname_off+64*(i+1)].split(b'\0')[0].decode('ascii','replace')
               for i in range(n_wb)]
    raw = d[names_off:names_off+name_tbl_len]
    names = [x.decode('ascii','replace') for x in raw.split(b'\0') if x]

    cues = []
    for i in range(n_simple):
        o = simple_off + i*3
        so = u32(d, o-0) if False else None
        # simple cue: byte flags + uint32 soundOffset  (9 bytes in XACT3)
    for i in range(n_complex):
        o = complex_off + i*15
        flags = u8(d, o)
        refs = []
        if (flags >> 2) & 1:
            parse_sound(d, u32(d, o+1), refs)
        else:
            vt = u32(d, o+1)
            if vt != 0xFFFFFFFF:
                nent = u16(d, vt); vflags = u16(d, vt+2)
                ttype = (vflags >> 3) & 7
                q = vt + 8
                for j in range(nent):
                    if ttype == 0:
                        refs.append((u8(d, q+2), u16(d, q)))
                        q += 5
                    elif ttype == 1:
                        parse_sound(d, u32(d, q), refs); q += 6
                    else:
                        break
        nm = names[n_simple + i] if n_simple + i < len(names) else '<cue%d>' % i
        cues.append((nm, refs))
    return dict(bank=bank_name, wbnames=wbnames, cues=cues,
                n_simple=n_simple, n_complex=n_complex, n_sounds=n_sounds,
                names=names)

if __name__ == '__main__':
    for p in sys.argv[1:]:
        b = parse(p)
        print('== %s  banks=%s simple=%d complex=%d sounds=%d names=%d' % (
            b['bank'], b['wbnames'], b['n_simple'], b['n_complex'], b['n_sounds'], len(b['names'])))
        bad = sum(1 for n,r in b['cues'] if len(r)!=1)
        print('   cues with !=1 wave ref: %d' % bad)
        for n, r in b['cues'][:12]:
            print('   %-22s -> %s' % (n, ['%s#%d' % (b['wbnames'][w] if w < len(b['wbnames']) else w, t) for w,t in r]))
