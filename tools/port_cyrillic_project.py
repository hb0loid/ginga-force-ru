"""Port hand-drawn Cyrillic from one font's project into another font.

J4ButtonMedium and J4ButtonSmall are the same typeface at slightly different
sizes, and the areas used for the drawn letters happen to be free in both
atlases. That makes the work transferable: copy the pixels into the target
atlas at the same coordinates, keep the rectangles, and re-base `top` against
the target's own baseline.

What is NOT copied is the target's own Latin -- it keeps its records untouched,
so only the Cyrillic comes across. The letters will render at the source font's
size, which is the honest trade being made here and is printed as a warning.
"""
import argparse
import base64
import io
import json
import sys
from pathlib import Path

from PIL import Image

CYR = range(0x0400, 0x0530)


def atlas_of(project, fallback_png):
    d = project.get('atlas_data')
    if d and ',' in d:
        return Image.open(io.BytesIO(base64.b64decode(d.split(',', 1)[1]))).convert('RGBA')
    return Image.open(fallback_png).convert('RGBA')


def to_data_url(im):
    buf = io.BytesIO()
    im.save(buf, format='PNG')
    return 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode('ascii')


def sgn(v):
    return v - 65536 if v > 32767 else v


def gap_of(glyphs, scale):
    """Median (advance - w - left) over uppercase Latin, in units.

    Both formats store x/y/w/h in ATLAS PIXELS and left/top/advance in units,
    so w has to be divided by the scale before the three can be compared.
    """
    vals = []
    for g in glyphs:
        if 0x41 <= g['code'] <= 0x5A and g.get('w'):
            adv = g.get('advance', g.get('adv')) or 0
            vals.append(adv - g['w'] // scale - sgn(g.get('left', 0)))
    vals.sort()
    return vals[len(vals) // 2] if vals else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--from-project', required=True)
    ap.add_argument('--to-table', required=True, help='fonts/atlases/<Target>.json')
    ap.add_argument('--to-png', required=True, help='fonts/atlases/<Target>.png')
    ap.add_argument('--out', required=True)
    ap.add_argument('--with-pixels', action='store_true',
                    help='also copy the drawn artwork; off by default, so only '
                         'coordinates and metrics come across')
    a = ap.parse_args()

    src = json.load(open(a.from_project, encoding='utf-8'))
    dst = json.load(open(a.to_table, encoding='utf-8'))

    if src['scale'] != dst['scale']:
        raise SystemExit('scale differs (%s vs %s): pixels would not line up'
                         % (src['scale'], dst['scale']))
    scale = src['scale']
    sbu, dbu = src['baseline_units'], dst['baseline_units']
    if not dbu:
        raise SystemExit('target baseline_units is 0; measure it before porting')

    drawn = [g for g in src['glyphs'] if g['code'] in CYR]
    if not drawn:
        raise SystemExit('source project has no Cyrillic')

    dst_atlas = Image.open(a.to_png).convert('RGBA')

    # Refuse to hand over rectangles the target font already uses.
    occupied = [(g['x'], g['y'], g['w'], g['h'], g['code'])
                for g in dst['glyphs'] if g.get('w') and g.get('h')]
    clash = []
    for d in drawn:
        for (x, y, w, h, code) in occupied:
            if d['x'] < x + w and x < d['x'] + d['w'] and d['y'] < y + h and y < d['y'] + d['h']:
                clash.append('%s↔U+%04X' % (d['ch'], code))
                break
    if clash:
        raise SystemExit('drawn letters overlap target glyphs: ' + ' '.join(clash[:20]))

    out_atlas = dst_atlas.copy()
    if a.with_pixels:
        src_atlas = atlas_of(src, None)
        if src_atlas.size != dst_atlas.size:
            raise SystemExit('atlas sizes differ: %s vs %s' % (src_atlas.size, dst_atlas.size))
        for d in drawn:
            box = (d['x'], d['y'], d['x'] + d['w'], d['y'] + d['h'])
            out_atlas.paste(src_atlas.crop(box), (d['x'], d['y']))

    shift = dbu - sbu
    ported = []
    for d in drawn:
        g = dict(d)
        g['top'] = d['top'] + shift
        if g['top'] < 0:
            raise SystemExit('%s would need top=%d; the target baseline sits too high'
                             % (d['ch'], g['top']))
        ported.append(g)

    latin = [{'ch': g['ch'], 'code': g['code'], 'x': g['x'], 'y': g['y'],
              'w': g['w'], 'h': g['h'], 'left': g['left'], 'top': g['top'],
              'adv': g.get('advance', g.get('adv')), 'isNew': False}
             for g in dst['glyphs']]

    project = {
        'kind': 'glyph-mapper-project', 'version': 2,
        'font': dst['font'], 'atlas_png': dst.get('atlas_png'),
        'atlas_size': list(out_atlas.size),
        'atlas_data': to_data_url(out_atlas),
        'scale': scale, 'baseline_units': dbu, 'guide_y': None,
        'glyphs': latin + ported,
    }
    Path(a.out).write_text(json.dumps(project, ensure_ascii=False, indent=1), encoding='utf-8')

    sgap, dgap = gap_of(src['glyphs'], scale), gap_of(dst['glyphs'], scale)
    print('перенесено букв: %d (%s)'
          % (len(ported), 'с пикселями' if a.with_pixels else 'только координаты и метрики'))
    print('базовая линия %d -> %d, top сдвинут на %+d' % (sbu, dbu, shift))
    print('межбуквенный зазор латиницы: источник %+d, приёмник %+d%s'
          % (sgap, dgap, '' if sgap == dgap else '  <- advance стоит подправить'))
    print('высота заглавных (единиц): источник %.1f, приёмник %.1f'
          % (cap(src['glyphs'], scale), cap(dst['glyphs'], scale)))
    print('записано %s' % a.out)
    return 0


def cap(glyphs, scale):
    codes = {ord(c) for c in 'HNOEAC'}
    hs = [g['h'] / scale for g in glyphs if g['code'] in codes and g.get('h')]
    return sum(hs) / len(hs) if hs else 0


if __name__ == '__main__':
    raise SystemExit(main())
