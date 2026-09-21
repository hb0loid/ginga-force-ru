"""Publish the metrics the editor cannot see, starting with the space width.

A space has no picture, so it never appears among the drawn glyphs -- but it
does have an advance, and it differs per font: 7 units in J4FormCaption, 30 in
YuukiexTechnoExtraLarge. The editor was laying out its preview with a
hard-coded 8 for all of them, which made word spacing look wrong in exactly the
fonts where it matters most.

Reads the factory fonts and writes fonts/shipped_metrics.json.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sff_dump import parse_sff

SRC = ROOT / 'build/factory_fonts'
OUT = ROOT / 'fonts/shipped_metrics.json'


def main():
    if not SRC.exists():
        raise SystemExit('нет %s — запустите сначала tools/build_fonts.py' % SRC)
    out = {}
    for f in sorted(SRC.glob('*.sff')):
        try:
            glyphs = {g.code: g for g in parse_sff(f)[1]}
        except Exception:
            continue
        sp = glyphs.get(0x20)
        if sp is None:
            continue
        # left/top signed: в файле они uint16, а редактор и сборщик ждут знак
        s16 = lambda v: v - 65536 if v > 32767 else v
        out[f.stem] = {'space': sp.advance, 'space_w': sp.w,
                       # заводские left/top/adv каждого знака -- чтобы редактор мог
                       # вернуть их кнопкой, когда групповая правка задела лишнее
                       'glyphs': {str(c): [s16(g.left), s16(g.top), g.advance]
                                  for c, g in glyphs.items()}}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    print('шрифтов с пробелом: %d -> %s' % (len(out), OUT))
    for k, v in sorted(out.items()):
        print('  %-26s %d' % (k, v['space']))


if __name__ == '__main__':
    raise SystemExit(main())
