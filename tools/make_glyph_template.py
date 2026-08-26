"""Produce a hand-drawing template for one SnowFox texture font.

A glyph record stores its own x/y/w/h/left/top/advance, so a letter may live
anywhere in the atlas -- only the *record* is scarce, not the pixels. These
atlases are 30-60% empty, so the template lays out one generous, uniform cell
per Russian letter in that free area.

Outputs, next to each other:
  <name>_ORIGINAL.png   the shipped atlas, untouched, for style reference
  <name>_TEMPLATE.png   the atlas dimmed, with labelled cells and baselines
  <name>_CELLS.json     the same cells machine-readably, so a drawing can be
                        imported without guessing which blob is which letter

Draw white glyphs on a transparent layer inside the cells, sitting on the cyan
baseline, then export that layer alone at the same pixel size.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))

from patch_font_cyrillic_full import RUSSIAN_ALPHABET
from patch_font_cyrillic_probe import infer_scale
from sff_dump import parse_sff

LABEL_FONT = r'C:\Windows\Fonts\RobotoCondensed-Regular.ttf'


def cap_height(glyphs, scale):
    by = {g.code: g for g in glyphs}
    hs = [by[ord(c)].h for c in 'HNOEAC' if ord(c) in by and by[ord(c)].h]
    return int(round(sum(hs) / len(hs))) * scale if hs else 60


def baseline_units(glyphs):
    by = {g.code: g for g in glyphs}
    votes = [by[ord(c)].top + by[ord(c)].h for c in 'HNOEAC' if ord(c) in by]
    return max(set(votes), key=votes.count) if votes else 0


def donor_records(glyphs, count, use_lower_ascii):
    """Records that will be overwritten -- their pixels are free to reuse."""
    by = {g.code: g for g in glyphs}
    pool = []
    if use_lower_ascii:
        pool += [by[c] for c in range(ord('a'), ord('z') + 1) if c in by]
    pool += [g for g in glyphs
             if g.code > 0x7e and g.w > 0 and g.h > 0
             and (use_lower_ascii or chr(g.code).isalpha())
             and not (0x0400 <= g.code <= 0x052f)]
    pool = list(dict.fromkeys(pool))
    return sorted(pool, key=lambda g: g.w * g.h, reverse=True)[:count]


def free_mask(glyphs, size, scale, freed=(), pad=1):
    W, H = size
    used = np.zeros((H // scale, W // scale), bool)
    freed_codes = {g.code for g in freed}
    for g in glyphs:
        if g.w and g.h and g.code not in freed_codes:
            used[g.y:g.y + g.h + pad, g.x:g.x + g.w + pad] = True
    return used


def pack(used, cells, cw_u, ch_u, gap=1):
    uh, uw = used.shape
    out = {}
    for ch in cells:
        spot = None
        for y in range(0, uh - ch_u - gap):
            band = used[y:y + ch_u + gap]
            if band.all():
                continue
            for x in range(0, uw - cw_u - gap):
                if not band[:, x:x + cw_u + gap].any():
                    spot = (x, y)
                    break
            if spot:
                break
        if spot is None:
            out[ch] = None
            continue
        x, y = spot
        used[y:y + ch_u + gap, x:x + cw_u + gap] = True
        out[ch] = (x, y)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sff', required=True)
    ap.add_argument('--dds', required=True)
    ap.add_argument('--out-dir', required=True)
    ap.add_argument('--name', default=None)
    ap.add_argument('--chars', default=None,
                    help='default: full alphabet, or the 33 caps for compact fonts')
    ap.add_argument('--width-factor', type=float, default=1.45)
    ap.add_argument('--descender-factor', type=float, default=0.28)
    a = ap.parse_args()

    name = a.name or Path(a.sff).stem
    outdir = Path(a.out_dir)
    outdir.mkdir(parents=True, exist_ok=True)

    _, glyphs = parse_sff(Path(a.sff))
    atlas = Image.open(a.dds)
    atlas.load()
    atlas = atlas.convert('RGBA')
    scale = infer_scale(glyphs, atlas)
    W, H = atlas.size

    non_ascii = [g for g in glyphs if g.code > 0x7e and g.w > 0 and g.h > 0]
    chars = a.chars or (RUSSIAN_ALPHABET if len(non_ascii) >= len(RUSSIAN_ALPHABET)
                        else RUSSIAN_ALPHABET[:33])

    cap = cap_height(glyphs, scale)
    desc = int(round(cap * a.descender_factor))
    cell_w = int(round(cap * a.width_factor))
    cell_h = cap + desc
    cw_u = -(-cell_w // scale)
    ch_u = -(-cell_h // scale)

    # The records we take over stop being referenced, so their pixels are ours.
    freed = donor_records(glyphs, len(chars),
                          use_lower_ascii=len(non_ascii) < len(RUSSIAN_ALPHABET))
    used = free_mask(glyphs, (W, H), scale, freed=freed)
    spots = pack(used, list(chars), cw_u, ch_u)
    missing = [c for c, v in spots.items() if v is None]

    atlas.save(outdir / ('%s_ORIGINAL.png' % name))

    tpl = Image.new('RGBA', (W, H), (0, 0, 0, 255))
    dim = atlas.copy()
    dim.putalpha(dim.getchannel('A').point(lambda v: v // 3))
    tpl.alpha_composite(dim)
    d = ImageDraw.Draw(tpl)
    label = ImageFont.truetype(LABEL_FONT, max(14, cap // 4))

    cells = {}
    for ch, spot in spots.items():
        if spot is None:
            continue
        x, y = spot[0] * scale, spot[1] * scale
        base = y + cap
        d.rectangle((x, y, x + cell_w - 1, y + cell_h - 1),
                    outline=(255, 0, 200, 255))
        d.line((x, base, x + cell_w - 1, base), fill=(0, 220, 255, 255))
        d.text((x + 3, y + 1), ch, font=label, fill=(255, 0, 200, 255))
        cells[ch] = {'x': x, 'y': y, 'w': cell_w, 'h': cell_h,
                     'baseline': base, 'x_units': spot[0], 'y_units': spot[1]}

    tpl.save(outdir / ('%s_TEMPLATE.png' % name))
    (outdir / ('%s_CELLS.json' % name)).write_text(json.dumps({
        'font': name, 'atlas': [W, H], 'scale': scale,
        'cap_height_px': cap, 'descender_px': desc,
        'baseline_units': baseline_units(glyphs),
        'cell_px': [cell_w, cell_h], 'cells': cells,
    }, ensure_ascii=False, indent=2), encoding='utf-8')

    print('%s: atlas %dx%d scale=%dx cap=%dpx  cell=%dx%dpx  placed %d/%d%s'
          % (name, W, H, scale, cap, cell_w, cell_h,
             len(cells), len(chars),
             '' if not missing else '  NO ROOM FOR: %s' % ''.join(missing)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
