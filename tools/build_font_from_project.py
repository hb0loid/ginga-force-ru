"""Turn a Glyph Mapper project into a patched SnowFox font pair.

The project carries hand-drawn Cyrillic already composited into the atlas plus
one rectangle per letter. Building it means two things:

  * point 66 spare glyph RECORDS at those rectangles -- records are the scarce
    resource here, the pixels are not, so the donors keep their own artwork and
    simply stop being referenced;
  * write the drawn pixels into the DDS.

Coordinates in the project are atlas pixels; the SFF stores units, so
everything is divided by the atlas scale. The mapper already forces every
rectangle onto that grid, and this refuses to build if any slipped through.
"""
import argparse
import base64
import io
import json
import os
import sys
from dataclasses import replace
from pathlib import Path

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patch_font_cyrillic_additive import patch_dds_regions
from patch_font_cyrillic_inplace_full import patch_sff_records
from sff_dump import parse_sff


def load_atlas(project, fallback_png=None):
    data = project.get('atlas_data')
    if data and ',' in data:
        return Image.open(io.BytesIO(base64.b64decode(data.split(',', 1)[1]))).convert('RGBA')
    if fallback_png:
        return Image.open(fallback_png).convert('RGBA')
    raise SystemExit('project has no atlas_data and no --atlas was given')


def pick_donors(glyphs, count, keep_codes):
    """Records safe to repoint: non-ASCII letters the game never shows."""
    pool = [g for g in glyphs
            if g.code > 0x7e and g.w > 0 and g.h > 0
            and g.code not in keep_codes
            and not (0x0400 <= g.code <= 0x052F)]
    if len(pool) < count:
        raise SystemExit('need %d spare records, only %d available' % (count, len(pool)))
    # smallest first: the big cells are the ones worth keeping intact
    return sorted(pool, key=lambda g: (g.w * g.h, g.code))[:count]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', required=True)
    ap.add_argument('--sff', required=True, help='original .sff')
    ap.add_argument('--dds', required=True, help='original .dds')
    ap.add_argument('--out-dir', required=True)
    ap.add_argument('--atlas', default=None, help='PNG to use if the project has none')
    a = ap.parse_args()

    proj = json.load(open(a.project, encoding='utf-8'))
    scale = proj['scale']
    base_units = proj['baseline_units']
    if not base_units:
        raise SystemExit('baseline_units is 0 -- every top would be wrong')

    # Select by codepoint, not by the isNew flag: the flag is editor bookkeeping
    # and has been observed cleared on a round trip, while the Cyrillic block is
    # unambiguous and cannot be lost.
    drawn = [g for g in proj['glyphs'] if 0x0400 <= g['code'] <= 0x052F]
    if not drawn:
        raise SystemExit('project contains no Cyrillic glyphs')

    off = [g['ch'] for g in drawn if any(g[k] % scale for k in ('x', 'y', 'w', 'h'))]
    if off:
        raise SystemExit('off the %d px grid: %s' % (scale, ' '.join(off)))

    atlas = load_atlas(proj, a.atlas)
    props, glyphs = parse_sff(Path(a.sff))
    # Only printable ASCII must survive -- that is what the game renders for
    # Latin text. The accented block (À-ÿ, Œ, Š, dagger, per-mille, ...) is the
    # pool we spend: those records are never shown, and their pixels stay put
    # anyway, we merely stop pointing at them.
    keep = set(range(0x20, 0x7F))
    donors = pick_donors(glyphs, len(drawn), keep)

    by_code = {g.code: g for g in glyphs}
    template = by_code.get(ord('H')) or glyphs[0]

    slots, rects = [], []
    for g, donor in zip(sorted(drawn, key=lambda x: x['ch']), donors):
        target = replace(
            template,
            code=g['code'],
            x=g['x'] // scale, y=g['y'] // scale,
            w=g['w'] // scale, h=g['h'] // scale,
            left=g.get('left', 0) & 0xFFFF,
            top=g['top'],
            advance=g.get('adv', g.get('advance', g['w'] // scale)),
        )
        slots.append((g['ch'], donor, target))
        rects.append((g['x'], g['y'], g['w'], g['h']))

    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    sff_out = out / Path(a.sff).name
    dds_out = out / Path(a.dds).name
    patch_sff_records(Path(a.sff), slots, sff_out)
    dds_out.write_bytes(patch_dds_regions(Path(a.dds).read_bytes(), atlas, rects))

    print('atlas %s scale=%dx baseline=%d units' % (atlas.size, scale, base_units))
    print('repointed %d records; donors %s..%s'
          % (len(slots), hex(donors[0].code), hex(donors[-1].code)))
    print('wrote %s' % sff_out)
    print('wrote %s' % dds_out)

    # read the result back and prove the records say what we meant
    _, check = parse_sff(sff_out)
    got = {g.code: g for g in check}
    bad = []
    for ch, donor, target in slots:
        r = got.get(target.code)
        if not r or (r.x, r.y, r.w, r.h, r.top) != (target.x, target.y, target.w, target.h, target.top):
            bad.append(ch)
    print('round-trip check: %s' % ('OK, all %d match' % len(slots) if not bad
                                    else 'MISMATCH on ' + ' '.join(bad)))
    return 1 if bad else 0


if __name__ == '__main__':
    raise SystemExit(main())
