"""Dump the Japanese original for every key, so a page can show it by key.

review/all.tsv carries English and Russian but no Japanese: the batches were
made from the English build. The Japanese is worth having in front of you while
voicing -- it is the performance the actor gave -- and it is the only place the
speaker's tone survives, since the English is already an adaptation.

Writes review/ja.tsv with two columns: key, ja.
"""
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tsvfile

ROOT = Path(__file__).resolve().parent.parent
TXT = ROOT / 'extracted/data_sfa/txt'
OUT = ROOT / 'review/ja.tsv'
ENTRY = re.compile(r'\["([^"]+)"\]\s*=\s*\[=\[(.*?)\]=\]', re.S)


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from apply_words import read_words

    rows = []
    for name in ('en-US.lua', 'scenario_en-US.lua'):
        ja = TXT / name.replace('en-US', 'ja-JP')
        if ja.exists():
            rows += ENTRY.findall(ja.read_text(encoding='utf-8'))
    w = TXT / 'words_ja-JP.txt'
    if w.exists():
        rows += [(num, text) for num, text, _ in read_words(w) if num]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    tsvfile.write(OUT, ['key', 'ja'], [{'key': k, 'ja': v} for k, v in rows])
    print('ключей с японским: %d -> %s' % (len(rows), OUT))


if __name__ == '__main__':
    raise SystemExit(main())
