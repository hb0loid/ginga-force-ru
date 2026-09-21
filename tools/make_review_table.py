"""Merge every translation batch into one review table.

The batches are the working format -- one TSV per screen or chapter -- but for
reading through the whole translation they need to be one file. This produces
review/all.tsv with a `final` column the reviewer fills in, and folds any
existing final text back in, so re-running after new batches never discards
work already done.

Columns: file, key, en, ru (machine), final (reviewer), note
"""
import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tsvfile

ROOT = Path(__file__).resolve().parent.parent
SOURCES = [
    ('ui', ROOT / 'build/ru_story'),
    ('words', ROOT / 'build/ru_words'),
    ('story', ROOT / 'build/ru_scen'),
]
OUT = ROOT / 'review/all.tsv'


def load_existing(path):
    """Keep whatever the reviewer has already written."""
    if not path.exists():
        return {}
    return {(r['file'], r['key']): r.get('final', '') for r in tsvfile.read(path)}


def load_originals():
    """The true English, read from the pristine files.

    A batch records the value it replaced, which is not always the original: the
    batches that reverted a translation recorded Russian there. Taking `en` from
    the untouched corpus keeps the review sheet honest and lets the result apply
    cleanly back onto the game files.
    """
    import re
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from apply_words import read_words

    E = re.compile(r'\["([^"]+)"\]\s*=\s*\[=\[(.*?)\]=\]', re.S)
    txt = ROOT / 'build/txt_now/txt'
    out = {}
    for group, name in (('ui', 'en-US.lua'), ('story', 'scenario_en-US.lua')):
        p = txt / name
        if p.exists():
            for k, v in E.findall(p.read_text(encoding='utf-8')):
                out[(group, k)] = v
    p = txt / 'words_en-US.txt'
    if p.exists():
        for num, text, _ in read_words(p):
            if num:
                out[('words', num)] = text
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(OUT))
    a = ap.parse_args()
    out = Path(a.out)

    existing = tsvfile.read(out) if out.exists() else []
    keep = load_existing(out)
    cinema = [r for r in existing
              if r.get('file') in {'intro', 'epilogue', 'epilogue_easy',
                                   'epilogue_normal', 'epilogue_hard', 'outro'}]
    originals = load_originals()
    rows, seen, guessed = [], set(), 0
    for group, folder in SOURCES:
        if not folder.exists():
            continue
        for tsv in sorted(folder.glob('*.tsv')):
            if tsv.name == 'words_empty.tsv':
                continue
            with open(tsv, encoding='utf-8', newline='') as f:
                for r in csv.DictReader(f, delimiter='\t'):
                    key = r['key']
                    ident = (group, key)
                    if ident in seen:          # later batches win: reverts, fixes
                        rows = [x for x in rows if (x[0], x[1]) != ident]
                    seen.add(ident)
                    en = originals.get(ident)
                    if en is None:
                        en = json.loads(r['en_json'])
                        guessed += 1
                    rows.append([group, key, en,
                                 json.loads(r['ru_json']),
                                 keep.get(ident, ''),
                                 r.get('note', '')])

    rows.extend([[r.get('file', ''), r.get('key', ''), r.get('en', ''),
                  r.get('ru', ''), r.get('final', ''), r.get('note', '')]
                 for r in cinema])
    out.parent.mkdir(parents=True, exist_ok=True)
    # tabs and newlines are escaped so one row stays one line; nothing is quoted
    tsvfile.write(out, ['file', 'key', 'en', 'ru', 'final', 'note'], rows)

    done = sum(1 for r in rows if r[4].strip())
    by = {}
    for r in rows:
        by[r[0]] = by.get(r[0], 0) + 1
    print('строк в таблице: %d  (%s)'
          % (len(rows), ', '.join('%s %d' % (k, v) for k, v in sorted(by.items()))))
    print('уже вычитано: %d' % done)
    if guessed:
        print('оригинал взят из партии (в исходниках ключа нет): %d' % guessed)
    print('записано %s' % out)


if __name__ == '__main__':
    raise SystemExit(main())
