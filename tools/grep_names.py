import re, sys, collections
from pathlib import Path
sys.path.insert(0, 'tools')
from sfa_utils import iter_gzip_streams
GAME = Path(r"C:\Program Files (x86)\Steam\steamapps\common\GingaForce")
terms = [t.encode() for t in sys.argv[1:]]
files = sorted(GAME.glob('*.sfa')) + [GAME / 'GingaForce_x64_Release.exe']
for p in files:
    if '.bak' in p.name: continue
    data = p.read_bytes()
    blobs = [('raw', data)]
    try:
        blobs += [('gz%d' % i, un) for i, (_, _, un) in enumerate(iter_gzip_streams(data))]
    except Exception:
        pass
    hits = collections.Counter()
    ctx = {}
    for tag, b in blobs:
        for t in terms:
            for m in re.finditer(re.escape(t), b):
                hits[t.decode()] += 1
                ctx.setdefault(t.decode(), []).append(
                    (tag, b[max(0, m.start()-60):m.start()+60].decode('ascii', 'replace')))
    if hits:
        print('=== %s : %s' % (p.name, dict(hits)))
        for k, v in ctx.items():
            for tag, c in v[:3]:
                print('   [%s] %s: ...%s...' % (tag, k, c.replace(chr(10), ' ')))
