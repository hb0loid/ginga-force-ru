"""Turn the edited PNGs in textures/ru back into what the game reads.

For every PNG under textures/ru the original entry is pulled from its archive
(common.sfa from the factory backup), the picture is checked against it --
same size, a format we can write -- and re-encoded in the original's format
with the full mip chain, byte count verified. Results go to
build/textures/<archive>/<entry path>, and build/textures/<archive>.replace
lists them as ENTRY=PATH lines for sfa2_repack.

Files Photoshop saved to the wrong place are moved onto their key first when
the name is unambiguous (see texlib.adopt_strays).

    py -3.11 tools/build_textures.py
"""
import io
import sys
from pathlib import Path

from PIL import Image

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import texlib
import tsvfile
from sfa2 import open_archive
from sfa2_extract import entry_bytes

GAME = Path(r'C:\Program Files (x86)\Steam\steamapps\common\GingaForce')
FACTORY_COMMON = GAME / 'common.sfa.bak-20260607-171740'
RU = ROOT / 'textures/ru'
OUT = ROOT / 'build/textures'
TABLE = ROOT / 'review/textures.tsv'


def main():
    rows = {r['key']: r for r in tsvfile.read(TABLE)}
    for src, dst in texlib.adopt_strays(RU, set(rows)):
        print('подобрал %s -> %s' % (src, dst))

    todo = {}
    for p in sorted(RU.rglob('*.png')) if RU.exists() else []:
        key = texlib.key_of(p.relative_to(RU).as_posix())
        r = rows.get(key)
        if r is None:
            print('  ? %s — нет такой текстуры в манифесте, пропускаю' % p.relative_to(RU))
            continue
        # A font project owns both its SFF metrics and atlas.  An old PNG left
        # in the texture editor must never overwrite that atlas afterwards.
        if r['archive'] == 'common' and r['entry'].lower().startswith('fonts\\'):
            font = Path(r['entry']).stem.removesuffix('@3x')
            project = ROOT / 'fonts/projects' / (font + '.json')
            if project.exists():
                print('  = %s — управляется редактором шрифтов, пропускаю' % key)
                continue
        todo.setdefault(r['archive'], []).append((key, r, p))
    if not todo:
        print('в textures/ru нет правок')
        return 0

    OUT.mkdir(parents=True, exist_ok=True)
    built, failed = 0, []
    for arch, items in sorted(todo.items()):
        src = FACTORY_COMMON if arch == 'common' else GAME / (arch + '.sfa')
        ar = open_archive(str(src))
        entries = {e.name: e for e in ar['entries']}
        lines = []
        for key, r, p in items:
            e = entries.get(r['entry'])
            if e is None:
                failed.append('%s: записи %s нет в %s' % (key, r['entry'], src.name))
                continue
            try:
                im = Image.open(p).convert('RGBA')
                orig = entry_bytes(ar, e)
                if r['entry'].lower().endswith('.dds'):
                    data = texlib.build_dds(im, orig)
                else:
                    ow, oh = Image.open(io.BytesIO(orig)).size
                    if im.size != (ow, oh):
                        raise ValueError('размер %dx%d, а в игре %dx%d' % (im.width, im.height, ow, oh))
                    b = io.BytesIO()
                    im.save(b, format='PNG', optimize=True)
                    data = b.getvalue()
            except Exception as ex:
                failed.append('%s: %s' % (key, ex))
                continue
            dst = OUT / arch / r['entry'].replace('\\', '/')
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
            lines.append('%s=%s' % (r['entry'], dst))
            built += 1
            extra = ''
            last = getattr(texlib.build_dds, 'last', None)
            if r['entry'].lower().endswith('.dds') and last and r['format'].startswith('DXT'):
                extra = ', перекодировано блоков %d из %d' % last
                texlib.build_dds.last = None
            print('  %s  (%s, %d Б%s)' % (key, r['format'].split('(')[0], len(data), extra))
        (OUT / (arch + '.replace')).write_text('\n'.join(lines) + ('\n' if lines else ''),
                                               encoding='utf-8')
        print('%s: %d текстур' % (arch, len(lines)))

    print()
    print('собрано текстур: %d' % built)
    if failed:
        print('НЕ СОБРАЛИСЬ:')
        for f in failed:
            print('  ' + f)
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
