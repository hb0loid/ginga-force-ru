"""Find letters that sit higher or lower than the rest of their own alphabet.

The earlier checks only looked for ink hanging BELOW the baseline, so a glyph
lifted above the line slipped through -- which is how a raised `ш` reached the
game. This compares every letter's ink bottom against the median of the font's
own Cyrillic and reports both directions.
"""
import argparse
import base64
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image

CYR = range(0x0400, 0x0530)
DESC = set('рудцщфРУДЦЩ')      # tails below the line are expected here


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('projects', nargs='+')
    ap.add_argument('--tol', type=float, default=3.0, help='допуск в пикселях')
    a = ap.parse_args()

    bad_total = 0
    for path in a.projects:
        p = Path(path)
        j = json.loads(p.read_text(encoding='utf-8'))
        scale, bu = j['scale'], j['baseline_units']
        im = np.asarray(Image.open(io.BytesIO(base64.b64decode(
            j['atlas_data'].split(',', 1)[1]))).convert('RGBA'))[..., 3]

        rows = []
        for g in j['glyphs']:
            if g['code'] not in CYR:
                continue
            blk = im[g['y']:g['y'] + g['h'], g['x']:g['x'] + g['w']] > 128
            r = np.nonzero(blk.any(axis=1))[0]
            if not len(r):
                continue
            base = g['y'] + (bu - g['top']) * scale
            rows.append((g['ch'], (g['y'] + int(r[-1]) + 1) - base, g['top']))

        plain = [d for ch, d, _ in rows if ch not in DESC]
        if not plain:
            continue
        med = float(np.median(plain))
        bad = [(ch, d, t) for ch, d, t in rows
               if ch not in DESC and abs(d - med) > a.tol]
        bad_total += len(bad)
        print('%-26s букв %2d, обычный низ %+.0f px, выбиваются: %s'
              % (p.stem, len(rows), med,
                 'нет' if not bad else
                 '  '.join('%s %+dpx (top=%d)' % (c, d - med, t) for c, d, t in bad)))
    return 1 if bad_total else 0


if __name__ == '__main__':
    raise SystemExit(main())
