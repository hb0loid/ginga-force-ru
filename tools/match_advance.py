"""Bring letter spacing in line with the font's own Latin.

`advance - width - left` is the gap a font leaves after each glyph. Ported
metrics carry the SOURCE font's gap, which is not the target's: moving glyphs
from J4Message_Latin_Cn (gap -2) into J4ButtonMediumCn (gap 0) left every
Russian letter three units tight, so words would run together.

Shifts advance by whole units, the only step the format has, and never touches
Latin.
"""
import argparse
import json
import shutil
import statistics
from pathlib import Path

CYR = range(0x0400, 0x0530)


def sgn(v):
    return v - 65536 if v > 32767 else v


def gaps(glyphs, scale, pred):
    out = []
    for g in glyphs:
        if pred(g['code']) and g.get('w'):
            adv = g.get('adv') or g.get('advance') or 0
            out.append(adv - g['w'] // scale - sgn(g.get('left', 0)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', required=True)
    ap.add_argument('--apply', action='store_true')
    a = ap.parse_args()

    p = Path(a.project)
    j = json.loads(p.read_text(encoding='utf-8'))
    scale = j['scale']
    lat = gaps(j['glyphs'], scale, lambda c: 0x41 <= c <= 0x5A)
    cyr = gaps(j['glyphs'], scale, lambda c: c in CYR)
    if not lat or not cyr:
        raise SystemExit('нечего сравнивать')
    want, have = statistics.median(lat), statistics.median(cyr)
    delta = int(round(want - have))
    print('%s: зазор латиницы %+.0f, кириллицы %+.0f -> сдвиг advance на %+d'
          % (p.stem, want, have, delta))
    if delta == 0:
        print('   уже совпадает')
        return 0
    if not a.apply:
        print('   пробный прогон; добавьте --apply чтобы записать')
        return 0

    n = 0
    for g in j['glyphs']:
        if g['code'] in CYR:
            key = 'adv' if 'adv' in g else 'advance'
            g[key] = max(1, (g.get(key) or 0) + delta)
            n += 1
    shutil.copy2(p, p.with_suffix('.json.bak-advance'))
    p.write_text(json.dumps(j, ensure_ascii=False, indent=1), encoding='utf-8')
    print('   поправлено букв: %d (старое -> %s)' % (n, p.with_suffix('.json.bak-advance').name))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
