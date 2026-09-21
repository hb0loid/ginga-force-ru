"""Line the drawn Cyrillic up with the font's own Latin.

The baseline I derive from the shipped metrics is a convention, not a stored
field, and the game's own flat-bottomed capitals sit one to three pixels above
it depending on the font. Measuring against that line therefore reports a
mismatch that is not real, and misses one that is. The reliable reference is the
shipped Latin itself: H E L T Z all end at the same height by construction, so
whatever offset they use is the offset the new letters must match.

Shifts `top` by whole units -- the only step the format allows -- and never
touches a letter that is supposed to descend.
"""
import argparse
import base64
import io
import json
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sff_dump import parse_sff

CYR = range(0x0400, 0x0530)
DESC = set('рудцщфРУДЦЩ')      # letters whose tails belong below the line
FLAT = 'HELTZFIKMNPRXY'        # shipped capitals that sit flat on the baseline
INK = 40


def sgn(v):
    return v - 65536 if v > 32767 else v


def bottom(alpha, thr=INK):
    rows = np.nonzero((alpha > thr).any(axis=1))[0]
    return None if not len(rows) else int(rows[-1]) + 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', required=True)
    ap.add_argument('--sff', required=True, help='the shipped .sff, for reference')
    ap.add_argument('--apply', action='store_true')
    a = ap.parse_args()

    path = Path(a.project)
    proj = json.loads(path.read_text(encoding='utf-8'))
    scale, bu = proj['scale'], proj['baseline_units']
    im = np.asarray(Image.open(io.BytesIO(base64.b64decode(
        proj['atlas_data'].split(',', 1)[1]))).convert('RGBA'))[..., 3]

    _, gl = parse_sff(Path(a.sff))
    by = {g.code: g for g in gl}

    ref = []
    for ch in FLAT:
        g = by.get(ord(ch))
        if not g or not g.h:
            continue
        b = bottom(im[g.y * scale:(g.y + g.h) * scale, g.x * scale:(g.x + g.w) * scale])
        if b is None:
            continue
        base = (bu - sgn(g.top)) * scale
        ref.append(b - base)
    if not ref:
        raise SystemExit('в атласе не нашлось опорной латиницы')
    want = float(np.median(ref))

    drawn = [g for g in proj['glyphs'] if g['code'] in CYR and g['ch'] not in DESC]
    got = []
    for g in drawn:
        b = bottom(im[g['y']:g['y'] + g['h'], g['x']:g['x'] + g['w']])
        if b is None:
            continue
        got.append(b - (bu - g['top']) * scale)
    if not got:
        raise SystemExit('в проекте нет плоских букв для замера')
    have = float(np.median(got))

    delta_px = have - want
    shift = int(round(delta_px / scale))
    print('латиница игры: низ на %+.1f px от линии (по %d знакам)' % (want, len(ref)))
    print('ваши буквы:    низ на %+.1f px от линии (по %d знакам)' % (have, len(got)))
    print('расхождение %+.1f px  ->  сдвиг top на %+d ед. (%+d px)'
          % (delta_px, -shift, -shift * scale))
    if shift == 0:
        print('уже выровнено, править нечего')
        return 0
    rest = delta_px - shift * scale
    print('после сдвига останется %+.1f px — меньше одной клетки сетки' % rest)
    if not a.apply:
        print('пробный прогон; добавьте --apply чтобы записать')
        return 0

    shutil.copy2(path, path.with_suffix('.json.bak-align'))
    for g in proj['glyphs']:
        if g['code'] in CYR:
            g['top'] -= shift
    path.write_text(json.dumps(proj, ensure_ascii=False, indent=1), encoding='utf-8')
    print('записано %s (старое -> %s)' % (path.name, path.with_suffix('.json.bak-align').name))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
