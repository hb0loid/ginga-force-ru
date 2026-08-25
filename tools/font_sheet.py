"""Render glyph strips straight out of a SnowFox .sff/.dds pair.

The game has no TTF -- glyphs live in a texture atlas addressed by the SFF
table. This crops the atlas by those metrics so the shipped Latin and any
patched Cyrillic can be compared side by side at real proportions.
"""
import argparse
import os
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sff_dump import parse_sff


def load(sff_path, dds_path):
    props, glyphs = parse_sff(Path(sff_path))
    atlas = Image.open(dds_path)
    atlas.load()
    by_code = {g.code: g for g in glyphs}
    # '@3x' atlases store everything at triple the metric units.
    probe = [g for g in glyphs if g.w > 0 and g.h > 0]
    scale = 1
    if probe:
        need = max(g.x + g.w for g in probe)
        if need and atlas.size[0] // need >= 3:
            scale = 3
        elif atlas.size[0] >= need * 2:
            scale = 2
    return by_code, atlas, scale


def strip(by_code, atlas, scale, text, cell_h, pad=6, bg=(24, 28, 36)):
    """Lay glyphs out on a shared baseline.

    `top` is the offset from the line box down to the glyph box, so it -- not
    the crop height -- decides vertical placement. Ignoring it makes glyphs
    with descenders look raised and undersized, which would misrepresent the
    font being inspected.
    """
    items = []
    for ch in text:
        g = by_code.get(ord(ch))
        if not g or g.w == 0 or g.h == 0:
            items.append(None)
            continue
        box = (g.x * scale, g.y * scale, (g.x + g.w) * scale, (g.y + g.h) * scale)
        items.append((atlas.crop(box), g))

    # line height in ATLAS pixels: metric units are `scale` times smaller than
    # the pixels we actually crop, so the ratio has to be built in pixel space.
    line_px = max((g.top + g.h for it in items if it for _, g in [it]), default=1) * scale
    k = cell_h / line_px

    w = pad
    for it in items:
        w += (int(it[0].width * k) if it else int(cell_h * 0.4)) + pad
    out = Image.new('RGBA', (max(w, 1), int(cell_h + pad * 2)), bg + (255,))

    x = pad
    for it in items:
        if it is None:
            x += int(cell_h * 0.4) + pad
            continue
        im, g = it
        sw, sh = max(1, int(im.width * k)), max(1, int(im.height * k))
        out.alpha_composite(im.resize((sw, sh), Image.LANCZOS),
                            (int(x), int(pad + g.top * scale * k)))
        x += sw + pad
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sff', required=True)
    ap.add_argument('--dds', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--row', action='append', required=True,
                    help='LABEL=TEXT, repeatable')
    ap.add_argument('--cell', type=int, default=96)
    a = ap.parse_args()

    by_code, atlas, scale = load(a.sff, a.dds)
    print('atlas %s scale=%dx glyphs=%d' % (atlas.size, scale, len(by_code)))

    strips, labels = [], []
    for spec in a.row:
        label, _, text = spec.partition('=')
        labels.append(label)
        strips.append(strip(by_code, atlas, scale, text, a.cell))

    lw = 210
    width = lw + max(s.width for s in strips)
    height = sum(s.height for s in strips) + 8 * len(strips)
    sheet = Image.new('RGBA', (width, height), (24, 28, 36, 255))
    d = ImageDraw.Draw(sheet)
    y = 0
    for label, s in zip(labels, strips):
        sheet.alpha_composite(s, (lw, y))
        d.text((10, y + s.height // 2 - 6), label, fill=(190, 200, 215, 255))
        y += s.height + 8
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    sheet.convert('RGB').save(a.out)
    print('wrote %s (%dx%d)' % (a.out, width, height))


if __name__ == '__main__':
    main()
