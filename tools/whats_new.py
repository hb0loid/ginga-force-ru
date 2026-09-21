"""Say what a pending install would actually change, before it changes it.

Both installers happily rebuild and copy even when nothing moved, so a run that
did nothing looks exactly like a run that did everything -- which is how a font
edit got blamed on the font installer when the text installer had been started
by mistake. This compares what was just built against what the game currently
has and prints the difference in plain words.

    python tools/whats_new.py fonts build/fonts_ready "<game>\\common.sfa"
    python tools/whats_new.py text  build/ru_final   "<game>\\data.sfa"
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def plural(n, forms):
    """(шрифт, шрифта, шрифтов) -> нужная форма для n."""
    n = abs(n) % 100
    if 11 <= n <= 14:
        return forms[2]
    n %= 10
    return forms[0] if n == 1 else forms[1] if 2 <= n <= 4 else forms[2]


def extract(archive, filt, into):
    subprocess.run([sys.executable, str(TOOLS / 'sfa2_extract.py'),
                    str(archive), str(into), '--filter', filt],
                   check=True, capture_output=True)
    return into / filt


def fonts_report(built, live):
    """Group the 26 files back into the 13 fonts they belong to."""
    changed, same, missing = [], [], []
    for f in sorted(built.glob('*.sff')):
        name = f.stem
        dds = next((d for d in (built / (name + '@3x.dds'), built / (name + '.dds'))
                    if d.exists()), None)
        cur_sff = live / f.name
        cur_dds = live / dds.name if dds else None
        if not cur_sff.exists():
            missing.append(name)
            continue
        what = []
        if sha(f) != sha(cur_sff):
            what.append('таблица метрик')
        if dds and cur_dds and cur_dds.exists() and sha(dds) != sha(cur_dds):
            what.append('атлас')
        (changed if what else same).append((name, ', '.join(what)))
    return changed, same, missing


def text_report(built, live):
    changed, same = [], []
    for name in ('en-US.lua', 'scenario_en-US.lua', 'words_en-US.txt'):
        a, b = built / name, live / name
        if not b.exists():
            changed.append((name, 'в архиве нет'))
            continue
        if sha(a) == sha(b):
            same.append((name, ''))
            continue
        la = a.read_text(encoding='utf-8').splitlines()
        lb = b.read_text(encoding='utf-8').splitlines()
        n = sum(1 for x, y in zip(la, lb) if x != y) + abs(len(la) - len(lb))
        changed.append((name, 'строк изменено: %d' % n))
    return changed, same, []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('kind', choices=['fonts', 'text'])
    ap.add_argument('built')
    ap.add_argument('archive')
    a = ap.parse_args()

    built = Path(a.built)
    tmp = Path(tempfile.mkdtemp(prefix='ginga_diff_'))
    try:
        live = extract(a.archive, 'fonts' if a.kind == 'fonts' else 'txt', tmp)
        if a.kind == 'fonts':
            changed, same, missing = fonts_report(built, live)
            forms = ('шрифт', 'шрифта', 'шрифтов')
        else:
            changed, same, missing = text_report(built, live)
            forms = ('файл', 'файла', 'файлов')

        total = len(changed) + len(same) + len(missing)
        if not changed and not missing:
            print('  Изменений нет: в игре уже стоит ровно это (%d %s).'
                  % (total, plural(total, forms)))
        else:
            print('  Изменится: %d из %d' % (len(changed) + len(missing), total))
            for name, what in changed:
                print('    %s%s' % (name, ' — ' + what if what else ''))
            for name in missing:
                print('    %s — в игре такого нет' % name)
            if same:
                print('  Без изменений: %d' % len(same))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
