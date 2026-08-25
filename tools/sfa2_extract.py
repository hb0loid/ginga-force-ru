"""Extract a SnowFoxArcFine archive using the real encrypted index.

Entry flags (f2): bit0 = gzip, bit8 = per-file AES-256-CTR.
Encrypted blobs start with a 96-byte crypto header: three 32-byte fields
(sizes come from globals 0x48e87c/0x48e880/0x48e884, all 32). The key is
sha256(field1 || field2) chained a further 127 times (global 0x48e888);
field3 supplies the CTR IV. The archive index itself uses the same cipher with
382 chained hashes -- see tools/sfa2.py.
"""
import os, sys, hashlib, zlib, argparse
from Crypto.Cipher import AES
from Crypto.Util import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sfa2 import open_archive

FILE_ITERS = 127
HDR = 96

def decrypt_blob(blob):
    h = hashlib.sha256(blob[:64]).digest()
    for _ in range(FILE_ITERS):
        h = hashlib.sha256(h).digest()
    ctr = Counter.new(128, initial_value=int.from_bytes(blob[64:80], 'big'))
    return AES.new(h, AES.MODE_CTR, counter=ctr).decrypt(blob[HDR:])

def entry_bytes(a, e):
    d, po = a['data'], a['payload_off']
    blob = d[po + e.f0: po + e.f0 + e.f1]
    if e.f2 & 0x100:
        blob = decrypt_blob(blob)
    if e.f2 & 0x001:
        blob = zlib.decompress(blob, 16 + zlib.MAX_WBITS)
    return blob

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('archive')
    ap.add_argument('outdir')
    ap.add_argument('--filter', default=None, help='substring of the entry name')
    a = ap.parse_args()
    ar = open_archive(a.archive)
    ok = bad = 0
    for e in ar['entries']:
        if a.filter and a.filter.lower() not in e.name.lower():
            continue
        try:
            data = entry_bytes(ar, e)
        except Exception as ex:
            print('  ! %-40s %s' % (e.name, ex)); bad += 1; continue
        if len(data) != e.f3:
            print('  ! %-40s size %d != %d' % (e.name, len(data), e.f3)); bad += 1; continue
        dst = os.path.join(a.outdir, e.name.replace(chr(92), os.sep))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, 'wb') as f:
            f.write(data)
        ok += 1
    print('extracted %d, failed %d -> %s' % (ok, bad, a.outdir))

if __name__ == '__main__':
    main()
