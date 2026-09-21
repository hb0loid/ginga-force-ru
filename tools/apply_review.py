"""Push the reviewed table back into the game files.

For every row the `final` column wins; where it is empty the machine draft
stands. Writes the three localisation files through the existing appliers, so
the same checks run -- key exists, original unchanged, printf specifiers and
line breaks preserved -- and nothing is written if any row fails.
"""
import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tsvfile

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / 'tools'

TARGETS = {
    'ui':    ('en-US.lua',       ROOT / 'build/txt_now/txt/en-US.lua',       'apply_translation.py'),
    'story': ('scenario_en-US.lua', ROOT / 'build/txt_now/txt/scenario_en-US.lua', 'apply_translation.py'),
    'words': ('words_en-US.txt', ROOT / 'build/txt_now/txt/words_en-US.txt', 'apply_words.py'),
}

# Runtime presentation overrides are kept out of the translation editor: these
# values are font identifiers, not text for translators to review.
UI_OVERRIDES = {
    'ResultForm.Button4.FontName': ('J4ButtonMediumCn', 'J4ButtonMedium'),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--table', default=str(ROOT / 'review/all.tsv'))
    ap.add_argument('--out-dir', default=str(ROOT / 'build/ru_final'))
    a = ap.parse_args()

    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    groups = {}
    for r in tsvfile.read(Path(a.table)):
        if True:
            g = r['file']
            if g not in TARGETS:
                continue
            final = (r.get('final') or '').strip()
            text = final if final else r['ru']
            groups.setdefault(g, []).append(
                (r['key'], r['en'].replace('\\n', '\n'), text.replace('\\n', '\n')))

    for key, (original, replacement) in UI_OVERRIDES.items():
        groups.setdefault('ui', []).append((key, original, replacement))

    rc = 0
    for g, items in groups.items():
        name, base, tool = TARGETS[g]
        # words keeps \n as two literal characters; the Lua tables use real ones
        literal = (tool == 'apply_words.py')
        tsv = out / (g + '.tsv')
        with open(tsv, 'w', encoding='utf-8', newline='') as f:
            w = csv.writer(f, delimiter='\t')
            w.writerow(['key', 'en_json', 'ru_json', 'note'])
            for key, en, ru in items:
                if literal:
                    en, ru = en.replace('\n', '\\n'), ru.replace('\n', '\\n')
                w.writerow([key, json.dumps(en, ensure_ascii=False),
                            json.dumps(ru, ensure_ascii=False), ''])
        dst = out / name
        r = subprocess.run([sys.executable, str(TOOLS / tool),
                            '--base', str(base), '--tsv', str(tsv), '--out', str(dst)],
                           capture_output=True, text=True, encoding='utf-8')
        print('=== %s (%d строк)' % (name, len(items)))
        print((r.stdout or '').rstrip())
        if r.returncode:
            print((r.stderr or '').rstrip())
            rc = 1
    if rc == 0:
        print()
        print('готово -> %s' % out)
        print('дальше: пересобрать data.sfa с этими тремя файлами')
    return rc


if __name__ == '__main__':
    raise SystemExit(main())
