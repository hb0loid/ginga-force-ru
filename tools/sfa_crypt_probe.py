"""Brute the small remaining unknowns (iteration count / mode / IV slice).

Layout recovered from 0x272240:
    [0:14]   "SnowFoxArcFine"
    [14:18]  u32 N        (size of the encrypted table)
    [18:50]  BufB         (passed to the cipher ctor as the 4th arg -> IV)
    [50:82]  BufA         (key seed)
    [82:82+N]             encrypted table, must start with "SnowFoxArchiveEntry"
"""
import hashlib, struct, sys, itertools
from Crypto.Cipher import AES
from Crypto.Util import Counter

MARK = b'SnowFoxArchiveEntry'

def chain(seed, n):
    h = seed
    for _ in range(n):
        h = hashlib.sha256(h).digest()
    return h

def try_all(path):
    d = open(path, 'rb').read()
    N = struct.unpack_from('<I', d, 14)[0]
    bufB, bufA = d[18:50], d[50:82]
    ct = d[82:82+N]
    print('%s  N=%d  ct=%d bytes' % (path, N, len(ct)))
    print('  BufB %s' % bufB[:16].hex())
    print('  BufA %s' % bufA[:16].hex())
    seeds = {'A': bufA, 'B': bufB}
    ivs = {'B[0:16]': bufB[:16], 'B[16:32]': bufB[16:], 'A[0:16]': bufA[:16],
           'zero': b'\0'*16}
    hits = []
    for sname, seed in seeds.items():
        for iters in (380, 381, 382, 383):
            key = chain(seed, iters)
            for ivname, iv in ivs.items():
                for mode in ('CTR', 'OFB', 'CFB', 'CBC', 'ECB'):
                    try:
                        if mode == 'CTR':
                            ctr = Counter.new(128, initial_value=int.from_bytes(iv, 'big'))
                            c = AES.new(key, AES.MODE_CTR, counter=ctr)
                        elif mode == 'OFB':
                            c = AES.new(key, AES.MODE_OFB, iv=iv)
                        elif mode == 'CFB':
                            c = AES.new(key, AES.MODE_CFB, iv=iv, segment_size=128)
                        elif mode == 'CBC':
                            c = AES.new(key, AES.MODE_CBC, iv=iv)
                        else:
                            c = AES.new(key, AES.MODE_ECB)
                        n = len(ct) - (len(ct) % 16) if mode in ('CBC', 'ECB') else len(ct)
                        pt = c.decrypt(ct[:n])
                    except Exception:
                        continue
                    if pt.startswith(MARK) or MARK in pt[:256]:
                        hits.append((sname, iters, ivname, mode, pt[:64]))
                        print('  *** HIT  seed=%s iters=%d iv=%s mode=%s' % (sname, iters, ivname, mode))
                        print('      %r' % pt[:80])
    if not hits:
        print('  no hit')
    return hits

if __name__ == '__main__':
    import os
    G = r"C:\Program Files (x86)\Steam\steamapps\common\GingaForce"
    for f in ('data.sfa', 'common.sfa'):
        try_all(os.path.join(G, f))
        print()
