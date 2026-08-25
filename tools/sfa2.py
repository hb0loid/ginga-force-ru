"""SnowFoxArcFine reader with the real (encrypted) index.

Layout:
    [0:14]      "SnowFoxArcFine"
    [14:18]     u32 N              size of the encrypted index
    [18:50]     iv_material        first 16 bytes are the AES-CTR IV
    [50:82]     key_seed
    [82:82+N]   index, AES-256-CTR, key = sha256 chained 382x over key_seed
    [82+N:]     payload

Index plaintext:
    "SnowFoxArchiveEntry" (19 bytes, no NUL), u32 entry_count, then per entry:
    u32 name_len, name, u32 f0, u32 f1, u32 f2, u32 f3, u32 f4
"""
import hashlib, struct, os, zlib
from Crypto.Cipher import AES
from Crypto.Util import Counter

MAGIC = b'SnowFoxArcFine'
INNER = b'SnowFoxArchiveEntry'
ITERS = 382

class Entry:
    __slots__ = ('name', 'name_raw', 'f0', 'f1', 'f2', 'f3', 'f4')
    def __repr__(self):
        return '<%s f0=%d f1=%d f2=%d f3=%d crc=0x%08x>' % (
            self.name, self.f0, self.f1, self.f2, self.f3, self.f4)

def derive_key(seed, iters=ITERS):
    h = seed
    for _ in range(iters):
        h = hashlib.sha256(h).digest()
    return h

def entry_crc(name, offset, stored_size, flags, unpacked_size):
    """Return the CRC stored at the end of an archive index record."""
    if isinstance(name, str):
        name = name.encode('cp932')
    fields = struct.pack('<IIII', offset, stored_size, flags, unpacked_size)
    return zlib.crc32(fields, zlib.crc32(name)) & 0xffffffff

def build_index(entries):
    out = bytearray(INNER)
    out += struct.pack('<I', len(entries))
    for e in entries:
        name = e.name_raw
        out += struct.pack('<I', len(name))
        out += name
        out += struct.pack('<IIIII', e.f0, e.f1, e.f2, e.f3, e.f4)
    return bytes(out)

def crypt_index(data, key, iv):
    ctr = Counter.new(128, initial_value=int.from_bytes(iv, 'big'))
    return AES.new(key, AES.MODE_CTR, counter=ctr).encrypt(data)

def read_index(data):
    assert data[:14] == MAGIC, 'not a SnowFoxArcFine archive'
    n = struct.unpack_from('<I', data, 14)[0]
    iv, seed = data[18:34], data[50:82]
    key = derive_key(seed)
    idx = crypt_index(data[82:82+n], key, iv)
    assert idx[:19] == INNER, 'index did not decrypt (got %r)' % idx[:19]
    count = struct.unpack_from('<I', idx, 19)[0]
    o = 23
    entries = []
    for _ in range(count):
        ln = struct.unpack_from('<I', idx, o)[0]; o += 4
        e = Entry()
        e.name_raw = idx[o:o+ln]
        e.name = e.name_raw.decode('cp932', 'replace'); o += ln
        e.f0, e.f1, e.f2, e.f3, e.f4 = struct.unpack_from('<IIIII', idx, o); o += 20
        entries.append(e)
    return dict(n=n, payload_off=82+n, entries=entries, index=idx,
                consumed=o, key=key, iv=iv)

def open_archive(path):
    d = open(path, 'rb').read()
    a = read_index(d)
    a['data'] = d
    a['path'] = path
    return a

if __name__ == '__main__':
    import sys
    G = r"C:\Program Files (x86)\Steam\steamapps\common\GingaForce"
    for f in (sys.argv[1:] or ['data.sfa', 'common.sfa']):
        p = f if os.path.isabs(f) or os.path.exists(f) else os.path.join(G, f)
        a = open_archive(p)
        es = a['entries']
        print('=== %s ===' % os.path.basename(p))
        print('  entries=%d  index=%d bytes (consumed %d)  payload_off=%d  filesize=%d'
              % (len(es), a['n'], a['consumed'], a['payload_off'], len(a['data'])))
        for e in es[:6]:
            print('   ', e)
        bad_crc = [e for e in es if entry_crc(
            e.name_raw, e.f0, e.f1, e.f2, e.f3) != e.f4]
        print('   index CRC: %d valid, %d invalid' %
              (len(es) - len(bad_crc), len(bad_crc)))
        print('   field ranges: f0 %d..%d  f1 %d..%d  f2 %d..%d  f3 %d..%d' % (
            min(x.f0 for x in es), max(x.f0 for x in es),
            min(x.f1 for x in es), max(x.f1 for x in es),
            min(x.f2 for x in es), max(x.f2 for x in es),
            min(x.f3 for x in es), max(x.f3 for x in es)))
