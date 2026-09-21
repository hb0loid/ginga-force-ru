"""Put a repainted atlas into an existing Glyph Mapper project.

Every rectangle in a project is an address into its atlas, so the replacement
has to be the same size, and the font's own Latin has to be untouched -- both
are checked before anything is written. Reports the ink level inside the drawn
letters against the shipped Latin, since a mismatch there is exactly the "too
bright" problem that prompted this.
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


def stats(arr, boxes):
    rgb, cover = [], 0
    for x, y, w, h in boxes:
        blk = arr[y:y + h, x:x + w]
        m = blk[..., 3] > 128
        if m.any():
            rgb.append(blk[..., :3][m].mean())
            cover += int(m.sum())
    return (sum(rgb) / len(rgb) if rgb else 0), cover


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', required=True)
    ap.add_argument('--png', required=True)
    ap.add_argument('--clean-png', required=True, help='shipped atlas, for comparison')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--match-rgb', action='store_true',
                    help="scale the drawn letters' colour to the font's own Latin")
    a = ap.parse_args()

    proj_path = Path(a.project)
    proj = json.loads(proj_path.read_text(encoding='utf-8'))
    new = Image.open(a.png).convert('RGBA')
    clean = Image.open(a.clean_png).convert('RGBA')

    want = tuple(proj['atlas_size'])
    if new.size != want:
        raise SystemExit('%s: размер %s, а проект ждёт %s'
                         % (Path(a.png).name, new.size, want))

    na, ca = np.asarray(new).astype(int), np.asarray(clean).astype(int)
    cyr = [g for g in proj['glyphs'] if g['code'] in CYR]
    lat = [g for g in proj['glyphs'] if g['code'] not in CYR and g.get('w') and g.get('h')]
    cbox = [(g['x'], g['y'], g['w'], g['h']) for g in cyr]
    lbox = [(g['x'], g['y'], g['w'], g['h']) for g in lat]

    # The font is drawn from alpha; a changed alpha inside a Latin box means the
    # shipped glyph was painted over, which no colour fix should ever do.
    hurt = []
    for x, y, w, h in lbox:
        d = np.abs(na[y:y + h, x:x + w, 3] - ca[y:y + h, x:x + w, 3])
        if (d > 8).sum():
            hurt.append((int((d > 8).sum()), x, y))
    empty = [g['ch'] for g in cyr
             if na[g['y']:g['y'] + g['h'], g['x']:g['x'] + g['w'], 3].max() < 16]

    new_rgb, new_cov = stats(na, cbox)
    ref_rgb, _ = stats(ca, lbox)
    print('%-18s %s' % (proj['font'], Path(a.png).name))
    print('   размер           %s — совпадает' % (new.size,))
    print('   букв в проекте   %d, пустых рамок %d %s' % (len(cyr), len(empty), ''.join(empty)))
    print('   покрытие пикселей %d' % new_cov)
    print('   RGB ваших букв   %.1f  против латиницы игры %.1f  (разница %+.1f)'
          % (new_rgb, ref_rgb, new_rgb - ref_rgb))
    print('   латиница задета  %s' % ('НЕТ' if not hurt else 'ДА, %d рамок' % len(hurt)))

    # Not fatal: the builder transplants only the Cyrillic rectangles into the
    # shipped DDS, so whatever happened to Latin inside this PNG never reaches
    # the game. Worth saying out loud, because the file is then a poor base to
    # repaint from later.
    if hurt:
        print('   ВНИМАНИЕ: в этом PNG задета латиница игры (%d рамок). В сборку она'
              % len(hurt))
        print('             не попадёт, но перерисовывать поверх такого файла не стоит.')
    if empty:
        raise SystemExit('отказ: часть рамок пустая')

    if a.match_rgb and abs(new_rgb - ref_rgb) > 1:
        arr = np.asarray(new).copy()
        for x, y, w, h in cbox:
            blk = arr[y:y + h, x:x + w]
            m = blk[..., 3] > 0
            blk[..., :3][m] = np.clip(blk[..., :3][m].astype(float)
                                      * (ref_rgb / new_rgb), 0, 255).astype(arr.dtype)
            arr[y:y + h, x:x + w] = blk
        new = Image.fromarray(arr, 'RGBA')
        got, _ = stats(np.asarray(new).astype(int), cbox)
        print('   цвет букв приведён к латинице игры: %.1f -> %.1f' % (new_rgb, got))

    if a.dry_run:
        return 0

    buf = io.BytesIO()
    new.save(buf, format='PNG')
    proj['atlas_data'] = 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode('ascii')
    shutil.copy2(proj_path, proj_path.with_suffix('.json.bak'))
    proj_path.write_text(json.dumps(proj, ensure_ascii=False, indent=1), encoding='utf-8')
    print('   записано в %s (старое -> %s)' % (proj_path.name, proj_path.with_suffix('.json.bak').name))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
