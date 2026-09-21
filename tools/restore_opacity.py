"""Undo a uniform layer-opacity reduction in a drawn atlas.

Two of the hand-drawn fonts came out with half their ink parked in a narrow
alpha band around 200 instead of 255, while the shipped glyphs of the same fonts
are 91% fully opaque. That is the signature of a layer left below 100% opacity,
not of antialiasing -- a feather would spread across the whole range instead of
forming a plateau.

Rescaling alpha by 255/plateau restores the solid core and stretches the real
antialiased edge in the same proportion, which is exactly the inverse of what
the editor did. Only the drawn rectangles are touched.
"""
import argparse
import base64
import io
import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image

CYR = range(0x0400, 0x0530)


def profile(a):
    ink = a[a > 0]
    if not len(ink):
        return 0.0, 0.0
    return 100 * (ink == 255).mean(), 100 * ((ink >= 192) & (ink <= 239)).mean()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', required=True)
    ap.add_argument('--apply', action='store_true')
    a = ap.parse_args()

    p = Path(a.project)
    j = json.loads(p.read_text(encoding='utf-8'))
    im = Image.open(io.BytesIO(base64.b64decode(j['atlas_data'].split(',', 1)[1]))).convert('RGBA')
    arr = np.asarray(im).copy()
    cyr = [g for g in j['glyphs'] if g['code'] in CYR]

    vals = np.concatenate([arr[g['y']:g['y'] + g['h'], g['x']:g['x'] + g['w'], 3].ravel()
                           for g in cyr])
    band = vals[(vals >= 150) & (vals <= 254)]
    if len(band) < vals.size * 0.05:
        print('%s: плато не найдено, править нечего' % p.stem)
        return 0
    plateau = float(np.median(band))
    k = 255.0 / plateau
    before = profile(vals)
    print('%s: плато на альфе %.0f, коэффициент %.3f' % (p.stem, plateau, k))
    print('   было: непрозрачных %.0f%%, в полосе 192-239 %.0f%%' % before)

    for g in cyr:
        sl = (slice(g['y'], g['y'] + g['h']), slice(g['x'], g['x'] + g['w']))
        blk = arr[sl][..., 3].astype(float)
        arr[sl][..., 3] = np.clip(np.rint(blk * k), 0, 255).astype(arr.dtype)

    after = profile(np.concatenate([arr[g['y']:g['y'] + g['h'],
                                        g['x']:g['x'] + g['w'], 3].ravel() for g in cyr]))
    print('   стало: непрозрачных %.0f%%, в полосе 192-239 %.0f%%' % after)
    if not a.apply:
        print('   пробный прогон; добавьте --apply чтобы записать')
        return 0

    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format='PNG')
    j['atlas_data'] = 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode('ascii')
    shutil.copy2(p, p.with_suffix('.json.bak-opacity'))
    p.write_text(json.dumps(j, ensure_ascii=False, indent=1), encoding='utf-8')
    print('   записано (старое -> %s)' % p.with_suffix('.json.bak-opacity').name)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
