"""Bring Cyrillic letter spacing in line with each font's own Latin.

The generated fonts inherited the source typeface's advance, which does not
match how this game spaces its own glyphs: measured per font, the shipped Latin
sits at a gap (advance - w - left) of 0 or -1, while the generated Cyrillic ran
to +3..+6. At three pixels per unit that is up to 18 px of air per letter, and
it reads as the text falling apart.

This rewrites only the advance of Cyrillic records, in place. Nothing else in
the table moves, so it is safe to run on an already-built font.
"""
import argparse
import statistics
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sff_dump import Glyph, parse_properties, parse_sff


def signed(v):
    return v - 65536 if v > 32767 else v


def latin_gap(glyphs):
    """The gap this font uses for its own uppercase Latin."""
    vals = [g.advance - g.w - signed(g.left)
            for g in glyphs if 0x41 <= g.code <= 0x5A and g.w]
    return int(statistics.median(vals)) if vals else 0


def rewrite(path, out, dry=False, shrink_only=True, skip=()):
    if path.stem in skip:
        return 'skip'
    _, glyphs = parse_sff(path)
    gap = latin_gap(glyphs)
    cyr = [g for g in glyphs if 0x0400 <= g.code <= 0x052F and g.w]
    if not cyr:
        return None
    before = statistics.median([g.advance - g.w - signed(g.left) for g in cyr])

    wanted = {}
    for g in cyr:
        adv = max(1, g.w + signed(g.left) + gap)
        # Only ever tighten. The complaint is letters drifting apart; adding air
        # to a font that is already tight would be a different change, and two
        # of the techno faces genuinely sit at a wide Latin gap.
        if shrink_only and adv >= g.advance:
            continue
        if adv != g.advance:
            wanted[g.code] = adv
    if dry or not wanted:
        return gap, before, len(wanted)

    data = bytearray(path.read_bytes())
    pos = 12
    while pos + 8 <= len(data):
        tag = bytes(data[pos:pos + 4])
        size = struct.unpack_from('<I', data, pos + 4)[0]
        if tag == b'glpt':
            start = pos + 8
            chunk = bytes(data[start:start + size])
            _, dpos = parse_properties(chunk)
            for off in range(dpos, len(chunk), 16):
                g = Glyph(*struct.unpack_from('<HHHHHHHH', chunk, off))
                if g.code in wanted:
                    struct.pack_into('<H', data, start + off + 14, wanted[g.code])
            break
        pos += 8 + size
    out.write_bytes(bytes(data))
    return gap, before, len(wanted)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', required=True, help='folder of .sff files to fix in place')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--allow-grow', action='store_true')
    ap.add_argument('--skip', action='append', default=[])
    a = ap.parse_args()
    d = Path(a.dir)
    print('%-32s %-8s %-10s %s' % ('ШРИФТ', 'латиница', 'было', 'изменено'))
    total = 0
    for p in sorted(d.glob('*.sff')):
        r = rewrite(p, p, a.dry_run, not a.allow_grow, set(a.skip))
        if r == 'skip':
            print('%-32s пропущен по просьбе' % p.stem)
            continue
        if r is None:
            print('%-32s кириллицы нет' % p.stem)
            continue
        gap, before, n = r
        total += n
        print('%-32s %-8d %-10s %d' % (p.stem, gap, ('%+.0f' % before), n))
    print()
    print('%s %d записей%s' % ('изменилось бы' if a.dry_run else 'изменено', total,
                               ' (пробный прогон)' if a.dry_run else ''))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
