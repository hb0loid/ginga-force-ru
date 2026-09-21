"""Paint unmistakable markers over chosen glyphs, to see which font a widget uses.

Measuring the shape of a rendered '?' narrows the field but cannot always split
two similar faces. Repainting a glyph settles it: whatever changes on screen is
drawn by the font that was marked. Each font gets a different number of bars so
several candidates can be told apart in a single run.

Only pixels inside the glyph's own rectangle are touched, and only the DDS is
rewritten -- the metric table is left exactly as shipped.
"""
import argparse
import os
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patch_font_cyrillic_additive import patch_dds_regions
from sff_dump import parse_sff


def tint(atlas, box, colour):
    """Recolour the ink in place, keeping the glyph readable.

    Wiping a glyph identifies the font but destroys the string it was part of;
    for a value like "2560x1440(165Hz)" it is far more useful to keep reading it
    while the colour says which font drew it."""
    x, y, w, h = box
    px = atlas.load()
    for j in range(y, y + h):
        for i in range(x, x + w):
            r, g, b, a = px[i, j]
            if a:
                px[i, j] = (colour[0], colour[1], colour[2], a)


def mark(atlas, box, bars, colour=(255, 255, 255)):
    """bars=0 -> solid block, else that many horizontal bars, in `colour`."""
    x, y, w, h = box
    fill = tuple(colour) + (255,)
    d = ImageDraw.Draw(atlas)
    d.rectangle((x, y, x + w - 1, y + h - 1), fill=(0, 0, 0, 0))   # wipe first
    if bars <= 0:
        d.rectangle((x, y, x + w - 1, y + h - 1), fill=fill)
        return
    step = h / (bars * 2 - 1)
    for i in range(bars):
        top = y + round(i * 2 * step)
        d.rectangle((x, top, x + w - 1, min(y + h - 1, top + max(1, round(step)) - 1)),
                    fill=fill)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--font', required=True)
    ap.add_argument('--sff', required=True)
    ap.add_argument('--dds', required=True)
    ap.add_argument('--atlas', required=True, help='clean atlas PNG of this font')
    ap.add_argument('--chars', required=True, help='characters to overpaint')
    ap.add_argument('--bars', type=int, default=0, help='0 = solid block')
    ap.add_argument('--color', default='255,255,255', help='R,G,B of the marker')
    ap.add_argument('--tint', action='store_true',
                    help='recolour the existing ink instead of overpainting it')
    ap.add_argument('--out-dir', required=True)
    a = ap.parse_args()

    _, glyphs = parse_sff(Path(a.sff))
    by = {g.code: g for g in glyphs}
    atlas = Image.open(a.atlas).convert('RGBA')
    need = max(g.x + g.w for g in glyphs if g.w)
    scale = 3 if atlas.size[0] / need >= 2.5 else 1

    colour = tuple(int(v) for v in a.color.split(','))
    if len(colour) != 3:
        raise SystemExit('--color хочет три числа: R,G,B')

    rects, done = [], []
    for ch in a.chars:
        g = by.get(ord(ch))
        if not g or not g.w or not g.h:
            print('   %r нет в шрифте, пропуск' % ch)
            continue
        box = (g.x * scale, g.y * scale, g.w * scale, g.h * scale)
        if a.tint:
            tint(atlas, box, colour)
        else:
            mark(atlas, box, a.bars, colour)
        rects.append(box)
        done.append(ch)
    if not rects:
        raise SystemExit('нечего помечать')

    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    dst = out / Path(a.dds).name
    dst.write_bytes(patch_dds_regions(Path(a.dds).read_bytes(), atlas, rects))
    print('%-28s помечено %-12s (%s, цвет %s)  -> %s'
          % (a.font, ''.join(done),
             'перекраска' if a.tint
             else ('сплошной блок' if a.bars <= 0 else '%d полос' % a.bars),
             a.color, dst.name))


if __name__ == '__main__':
    raise SystemExit(main())
