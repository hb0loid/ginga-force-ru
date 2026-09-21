"""Lay out a string exactly as the engine does, straight from a built font.

The editor preview draws from the project; this draws from the .sff/.dds that
are actually in the game. When the two disagree the difference is real, and
when they agree the disagreement was in the eye -- either way it settles the
argument instead of extending it.

    python tools/render_line.py --font J4Message_Latin --text "на «Магни»," --zoom 3
"""
import argparse
import sys
from pathlib import Path

from PIL import Image

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
from sff_dump import parse_sff


def sgn(v):
    return v - 65536 if v > 32767 else v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--font', default='J4Message_Latin')
    ap.add_argument('--dir', default=str(ROOT / 'build/fonts_ready'))
    ap.add_argument('--text', required=True)
    ap.add_argument('--zoom', type=int, default=3, help='1 = как в игре')
    ap.add_argument('--baseline', type=int, default=25)
    ap.add_argument('--out', default=str(ROOT / 'build/line.png'))
    a = ap.parse_args()

    d = Path(a.dir)
    sff = d / (a.font + '.sff')
    dds = next(p for p in (d / (a.font + '@3x.dds'), d / (a.font + '.dds')) if p.exists())
    glyphs = {chr(g.code): g for g in parse_sff(sff)[1]}
    atlas = Image.open(dds)
    atlas.load()
    atlas = atlas.convert('RGBA')

    # ширина в юнитах, потом всё разом масштабируем
    width = sum(glyphs[c].advance for c in a.text if c in glyphs)
    height = a.baseline + 8
    page = Image.new('RGBA', (max(width, 1), height), (23, 29, 39, 255))

    pen, missing = 0, []
    print('%-3s %4s %4s %5s %6s' % ('зн', 'adv', 'left', 'перо', 'чернила'))
    for ch in a.text:
        g = glyphs.get(ch)
        if g is None:
            missing.append(ch)
            continue
        if g.w and g.h:
            # атлас трёхкратный, метрики в юнитах
            piece = atlas.crop((g.x * 3, g.y * 3, (g.x + g.w) * 3, (g.y + g.h) * 3))
            piece = piece.resize((g.w, g.h), Image.LANCZOS)
            page.alpha_composite(piece, (max(0, pen + sgn(g.left)), sgn(g.top)))
        print('%-3s %4d %4d %5d %6s' % (ch if ch != ' ' else '_', g.advance,
                                        sgn(g.left), pen,
                                        '%d..%d' % (pen + sgn(g.left),
                                                    pen + sgn(g.left) + g.w)))
        pen += g.advance

    if a.zoom != 1:
        page = page.resize((page.width * a.zoom, page.height * a.zoom), Image.NEAREST)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    page.convert('RGB').save(out)
    print()
    print('ширина строки: %d юнитов' % pen)
    if missing:
        print('нет глифов: %s' % ' '.join(missing))
    print('записано %s (масштаб %dx)' % (out, a.zoom))


if __name__ == '__main__':
    raise SystemExit(main())
