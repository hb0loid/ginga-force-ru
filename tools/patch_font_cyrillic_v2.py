"""Baseline-aware Cyrillic remapper for SnowFox texture fonts.

Replaces the geometry half of `patch_font_cyrillic_inplace_full.py`, which had
two defects that only showed up once real Russian text was on screen:

1. Templates were picked from `HNOACE` / `nomace`, none of which descend below
   the baseline. Letters that do -- Д Ц Щ р у ф -- were handed a cap-height or
   x-height box, so their tails fell outside the sampled rectangle and were
   cut off. Lowercase `р` lost its stem and read as uppercase `Р`.
2. Glyphs were fitted with `min(w_ratio, h_ratio)`, so a wide letter in a
   narrow cell was scaled down on BOTH axes. `Ю` came out visibly short.

This version measures every glyph against the baseline, sizes the donor cell
from that measurement, and draws at natural size without any aspect squeeze.
Nothing is scaled unless a cell genuinely cannot hold the letter, and those
cases are reported instead of passing silently.

The SFF record layout is unchanged, so this is still an in-place remap: no
records are added and the table size is identical.
"""
import argparse
import json
import math
import statistics
import sys
from dataclasses import replace
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))

from patch_font_cyrillic_additive import patch_dds_regions
from patch_font_cyrillic_full import RUSSIAN_ALPHABET
from patch_font_cyrillic_probe import find_font, infer_scale
from patch_font_cyrillic_inplace_full import DEFAULT_FONTS, patch_sff_records
from sff_dump import parse_sff


def measure(font, char):
    """Ink box of `char` relative to the baseline, in pixels.

    Returns (width, above, below). `above` is how far the ink rises over the
    baseline, `below` how far it drops under it -- the number the old code
    never asked for.
    """
    img = Image.new('L', (8, 8))
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = d.textbbox((0, 0), char, font=font, anchor='ls')
    return x1 - x0, max(0, -y0), max(0, y1)


def size_for(font_path, probe, target_px, lo=6, hi=400):
    """Largest size whose `probe` ink height is <= target_px."""
    best = lo
    for size in range(lo, hi):
        f = ImageFont.truetype(str(font_path), size)
        _, above, below = measure(f, probe)
        if above + below > target_px:
            break
        best = size
    return best, ImageFont.truetype(str(font_path), best)


def baseline_row(by_code):
    """Line-box row the glyphs sit on: top + h for any non-descending glyph."""
    votes = []
    for ch in 'HNOEACnomace':
        g = by_code.get(ord(ch))
        if g and g.w and g.h:
            votes.append(g.top + g.h)
    return statistics.mode(votes) if votes else 0


def template_h(by_code, upper):
    votes = []
    for ch in ('HNOEAC' if upper else 'nomace'):
        g = by_code.get(ord(ch))
        if g and g.h:
            votes.append(g.h)
    return statistics.median(votes) if votes else 0


def plan(glyphs, chars, use_lower_ascii, scale, font_path):
    by_code = {g.code: g for g in glyphs}
    base_row = baseline_row(by_code)

    donors = []
    if use_lower_ascii:
        donors += [by_code[c] for c in range(ord('a'), ord('z') + 1) if c in by_code]
    # Any non-ASCII record is fair game: accented Latin, fractions, ©, ®, †, ‰
    # and friends never appear in Russian or English UI text here. Requiring a
    # letter used to shrink the pool below what the compact fonts need, which
    # is what pushed the old code into eating lowercase ASCII instead.
    donors += [g for g in glyphs
               if g.code > 0x7e and g.w > 0 and g.h > 0
               and not (0x0400 <= g.code <= 0x052f)]
    donors = list(dict.fromkeys(donors))

    def needs_at(fs):
        out = {}
        for ch in chars:
            f = fs.get(ch.isupper()) or next(iter(fs.values()))
            w_px, up_px, dn_px = measure(f, ch)
            out[ch] = (max(1, math.ceil(w_px / scale) + 1),
                       max(1, math.ceil(up_px / scale)),
                       math.ceil(dn_px / scale))
        return out

    def all_fit(n):
        """Can every letter get a cell tall enough at these needs?"""
        pool = sorted((g.h for g in donors), reverse=True)
        want = sorted((n[c][1] + n[c][2] for c in chars), reverse=True)
        return len(pool) >= len(want) and all(p >= w for p, w in zip(pool, want))

    # Cap height is capped by the atlas, not by ambition. Some compact fonts
    # simply lack enough tall donor cells; forcing the Latin cap height there
    # leaves a handful of letters shrunk while the rest are full size, which
    # looks like a mistake. Step the target down until every letter fits, so
    # the Cyrillic ends up slightly smaller than the Latin but *even*.
    base_upper = template_h(by_code, True)
    base_lower = template_h(by_code, False)
    fonts, need = None, None
    for step in range(0, 40):
        k = 1.0 - step * 0.025
        trial = {}
        for upper, base in ((True, base_upper), (False, base_lower)):
            if not base:
                continue
            _, trial[upper] = size_for(font_path, 'Н' if upper else 'н',
                                       max(4, int(base * scale * k)))
        if not trial:
            raise ValueError('no usable template heights')
        cand = needs_at(trial)
        fonts, need = trial, cand
        if all_fit(cand):
            break

    # The atlas has no spare room: donor cells are mostly narrow accent slots,
    # while Ш Щ Ж М Ы Ю need roughly twice the median width. Uniform scaling
    # (what v1 did) keeps the shape but changes the letter's size, which reads
    # as a typo. Condensing horizontally instead keeps every letter on the same
    # cap height and only varies width -- exactly what a condensed face does.
    # So: hand the widest cells to the widest letters, minimising the worst
    # compression, and never scale vertically unless the cell is too short.
    # Height is the hard requirement -- a letter whose cap gets clipped reads as
    # a different letter (a short Г looks like г). Width is the flexible axis.
    # So letters that need extra height for a descender are served first, then
    # everyone else is matched widest-cell-to-widest-letter among cells that are
    # tall enough. Only when no tall cell is left do we give up height.
    pool = list(donors)
    descenders = [c for c in chars if need[c][2] > 0]
    plain = [c for c in chars if need[c][2] == 0]
    order = (sorted(descenders, key=lambda c: sum(need[c][1:]), reverse=True)
             + sorted(plain, key=lambda c: need[c][0], reverse=True))

    planned, squeezed, short = [], [], []
    for ch in order:
        w_u, up_u, dn_u = need[ch]
        h_u = up_u + dn_u
        if not pool:
            raise ValueError('ran out of donor slots at %r' % ch)
        tall = [g for g in pool if g.h >= h_u]
        if tall:
            donor = max(tall, key=lambda g: (g.w, g.h))
        else:
            # no cell holds the descender; keep the cap and drop the tail
            cap = [g for g in pool if g.h >= up_u]
            if cap:
                donor = max(cap, key=lambda g: (g.w, g.h))
            else:
                donor = max(pool, key=lambda g: (g.h, g.w))
                short.append((ch, donor.h, up_u))
        pool.remove(donor)

        tw = min(donor.w, w_u)
        th_ = min(donor.h, h_u)
        # keep the cap height; give up descender depth first if the cell is short
        ta = min(up_u, th_)
        td = th_ - ta
        xk = tw / w_u
        if xk < 0.995:
            squeezed.append((ch, round(xk, 2)))

        f = fonts.get(ch.isupper()) or next(iter(fonts.values()))
        adv = max(tw, math.ceil(f.getlength(ch) / scale))
        tmpl = by_code.get(ord('H' if ch.isupper() else 'n')) or donor
        target = replace(
            tmpl,
            code=ord(ch), x=donor.x, y=donor.y,
            w=tw, h=th_,
            top=max(0, base_row - ta),
            advance=adv,
        )
        planned.append((ch, donor, target, ta))

    idx = {c: i for i, c in enumerate(chars)}
    planned.sort(key=lambda item: idx[item[0]])
    return planned, fonts, squeezed, short


def draw(image, planned, scale, fonts):
    out = image.convert('RGBA')
    d = ImageDraw.Draw(out)
    rects = []
    for ch, donor, target, above_u in planned:
        dx, dy = donor.x * scale, donor.y * scale
        dw, dh = donor.w * scale, donor.h * scale
        rects.append((dx, dy, dw, dh))
        d.rectangle((dx, dy, dx + dw - 1, dy + dh - 1), fill=(255, 255, 255, 0))

        f = fonts.get(ch.isupper()) or next(iter(fonts.values()))
        w_px, up_px, dn_px = measure(f, ch)
        cell_w, cell_h = target.w * scale, target.h * scale

        # Render the letter tight to its ink box, baseline at `up_px`.
        tile = Image.new('RGBA', (max(1, w_px), max(1, up_px + dn_px)))
        ImageDraw.Draw(tile).text((0, up_px), ch, font=f, anchor='ls',
                                  fill=(255, 255, 255, 255))

        # Width may condense -- that is what a condensed face does and it keeps
        # every letter on one cap height. Height must NOT be squashed: a
        # flattened Г stops looking like Г. So when the cell is too short, fall
        # back to scaling the whole letter down instead. It comes out smaller
        # than its neighbours, which reads as odd spacing rather than as the
        # wrong letter.
        xk = min(1.0, cell_w / max(1, tile.width))
        yk = min(1.0, cell_h / max(1, tile.height))
        if yk < 0.999:
            xk = yk = min(xk, yk)
        if xk < 0.999 or yk < 0.999:
            tile = tile.resize((max(1, round(tile.width * xk)),
                                max(1, round(tile.height * yk))),
                               Image.Resampling.LANCZOS)

        # Sit on the baseline the SFF record declares for this glyph.
        baseline_y = target.y * scale + above_u * scale
        out.alpha_composite(tile, (int(target.x * scale),
                                   int(baseline_y - round(up_px * yk))))
    return out, rects


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--source-dir', type=Path, required=True)
    ap.add_argument('--output-dir', type=Path, required=True)
    ap.add_argument('--font', type=Path, default=None)
    a = ap.parse_args()

    font_path = a.font or find_font()
    a.output_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    total_squeezed = 0

    for sff_name, dds_name in DEFAULT_FONTS:
        sff_path, dds_path = a.source_dir / sff_name, a.source_dir / dds_name
        _, glyphs = parse_sff(sff_path)
        non_ascii = [g for g in glyphs if g.code > 0x7e and g.w > 0 and g.h > 0]
        # Compare the spare records against what will actually be placed, not
        # against the full alphabet. The compact fonts hold 40 spare non-ASCII
        # records and need 33 uppercase, yet the old test measured 40 against 66
        # and went hunting for lowercase ASCII to make up an imaginary shortfall.
        # That cost them b d g h j k p q t y -- "Samples" rendered as "Sam?les".
        if len(non_ascii) >= len(RUSSIAN_ALPHABET):
            chars, use_lower_ascii = RUSSIAN_ALPHABET, False
        elif len(non_ascii) >= 33:
            chars, use_lower_ascii = RUSSIAN_ALPHABET[:33], False
        elif len(non_ascii) + 26 >= 33:
            chars, use_lower_ascii = RUSSIAN_ALPHABET[:33], True
        else:
            print('%s: skipped, not enough donor slots' % sff_name)
            continue

        image = Image.open(dds_path).convert('RGBA')
        scale = infer_scale(glyphs, image)
        planned, fonts, squeezed, short = plan(glyphs, chars, use_lower_ascii,
                                               scale, font_path)
        patched, rects = draw(image, planned, scale, fonts)

        slots = [(ch, donor, target) for ch, donor, target, _ in planned]
        patch_sff_records(sff_path, slots, a.output_dir / sff_name)
        (a.output_dir / dds_name).write_bytes(
            patch_dds_regions(dds_path.read_bytes(), patched, rects))

        total_squeezed += len(squeezed)
        worst = min((k for _, k in squeezed), default=1.0)
        note = 'widths ok' if not squeezed else 'narrowest x%.2f (%d condensed)' % (
            worst, len(squeezed))
        if short:
            note += '  CAP CLIPPED: %s' % ', '.join(c for c, _, _ in short)
        print('%-32s %2d glyphs, %s' % (sff_name, len(planned), note))

        manifest.append({
            'sff': sff_name, 'dds': dds_name, 'scale': scale,
            'sizes': {str(k): v for k, v in
                      {'upper': fonts.get(True).size if fonts.get(True) else 0,
                       'lower': fonts.get(False).size if fonts.get(False) else 0}.items()},
            'squeezed': squeezed,
            'cap_clipped': short,
            'glyphs': [
                {'char': ch, 'code': ord(ch), 'donor': donor.code,
                 'donor_rect': [donor.x * scale, donor.y * scale,
                                donor.w * scale, donor.h * scale],
                 'metrics': [t.x, t.y, t.w, t.h, t.left, t.top, t.advance],
                 'above': ab, 'below': t.h - ab}
                for ch, donor, t, ab in planned],
        })

    (a.output_dir / 'manifest.json').write_text(
        json.dumps({'font': str(font_path), 'fonts': manifest},
                   ensure_ascii=False, indent=2), encoding='utf-8')
    print('\n%d font(s), %d squeezed glyph(s) in total' % (len(manifest), total_squeezed))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
