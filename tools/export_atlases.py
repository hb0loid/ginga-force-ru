"""Export every SnowFox font as an editable PNG atlas plus its coordinate map.

A glyph record is `x, y, w, h, left, top, advance` -- the same model a
GameMaker-style bitmap font uses. The JSON here carries those numbers in atlas
PIXELS (already multiplied by the atlas scale) so they line up with the PNG
one-to-one, and keeps the raw unit values alongside for the repacker.
"""
import json, os, sys
from pathlib import Path
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sff_dump import parse_sff
from patch_font_cyrillic_probe import infer_scale


def pair_up(src):
    """Match each .sff with its .dds (same stem, optionally '@3x')."""
    dds = {p.name: p for p in src.glob('*.dds')}
    out = []
    for sff in sorted(src.glob('*.sff')):
        for cand in (sff.stem + '@3x.dds', sff.stem + '.dds'):
            if cand in dds:
                out.append((sff, dds[cand]))
                break
        else:
            print('  ! no atlas for %s' % sff.name)
    return out


def main():
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2])
    dst.mkdir(parents=True, exist_ok=True)
    index = []
    for sff, dds in pair_up(src):
        name = sff.stem
        _, glyphs = parse_sff(sff)
        atlas = Image.open(dds)
        atlas.load()
        atlas = atlas.convert('RGBA')
        s = infer_scale(glyphs, atlas)
        atlas.save(dst / (name + '.png'))

        live = [g for g in glyphs if g.w and g.h]
        votes = [g.top + g.h for g in live if chr(g.code) in 'HNOEAC']
        baseline = max(set(votes), key=votes.count) if votes else 0
        cyr = sum(1 for g in live if 0x400 <= g.code <= 0x52F)

        data = {
            'font': name,
            'atlas_png': name + '.png',
            'atlas_size': list(atlas.size),
            'scale': s,
            'baseline_units': baseline,
            'baseline_px': baseline * s,
            'glyph_count': len(live),
            'cyrillic_present': cyr,
            'note': 'x/y/w/h are atlas pixels; *_units are the raw SFF values',
            'glyphs': [{
                'ch': chr(g.code), 'code': g.code,
                'x': g.x * s, 'y': g.y * s, 'w': g.w * s, 'h': g.h * s,
                'x_units': g.x, 'y_units': g.y, 'w_units': g.w, 'h_units': g.h,
                'left': g.left, 'top': g.top, 'advance': g.advance,
            } for g in live],
        }
        (dst / (name + '.json')).write_text(
            json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
        index.append({'font': name, 'atlas': list(atlas.size), 'scale': s,
                      'glyphs': len(live), 'cyrillic': cyr,
                      'baseline_px': baseline * s})
        print('%-30s %9s  scale=%dx  %3d glyphs  baseline y=%d px'
              % (name, '%dx%d' % atlas.size, s, len(live), baseline * s))

    (dst / '_index.json').write_text(
        json.dumps(index, ensure_ascii=False, indent=1), encoding='utf-8')
    print('\n%d fonts -> %s' % (len(index), dst))


if __name__ == '__main__':
    raise SystemExit(main())
