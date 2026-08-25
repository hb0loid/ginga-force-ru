import re, sys, os, collections
from pathlib import Path
sys.path.insert(0, 'tools')
from sfa_utils import iter_gzip_streams

GAME = Path(r"C:\Program Files (x86)\Steam\steamapps\common\GingaForce")
# asset paths that look like character art / portraits
PAT = re.compile(rb'[A-Za-z0-9_\/]*(?:Stand|Face|Bust|Cut|Chara|Pilot|Portrait)[A-Za-z0-9_\/]*\.(?:png|dds|tga)', re.I)

def scan(path):
    names = collections.Counter()
    data = path.read_bytes()
    try:
        for _, _, un in iter_gzip_streams(data):
            for m in PAT.findall(un):
                names[m.decode('ascii', 'replace')] += 1
    except Exception as e:
        print('   (stream error in %s: %s)' % (path.name, e))
    # also scan raw, some archives don't expose gzip
    for m in PAT.findall(data):
        names[m.decode('ascii', 'replace')] += 1
    return names

targets = sys.argv[1:] or ['common.sfa'] + ['stage_%s.sfa' % c for c in 'abcdefghixyz'] + \
          ['J4Opening.sfa', 'J4Credits.sfa', 'J4EndingMonologue.sfa', 'data.sfa']
for t in targets:
    p = GAME / t
    if not p.exists():
        continue
    names = scan(p)
    if not names:
        continue
    print('=== %s (%d distinct) ===' % (t, len(names)))
    for n, c in sorted(names.items()):
        print('   %s' % n)
