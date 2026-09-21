"""Apply a translation TSV to words_*.txt.

Same contract as apply_translation, different container: this file is a numbered
CSV (`id,text`) rather than a Lua table, with \\n written literally as two
characters. Refuses to write if anything fails, so a broken file cannot reach a
repack.

Checks per row:
  * the id exists
  * the recorded original still matches the file
  * printf specifiers are preserved, in the same order -- these strings feed
    HUD and table layout, where %2d and %8s carry field widths
  * the literal \\n count matches, so a message keeps its line breaks
"""
import argparse
import csv
import json
import re
import sys
from pathlib import Path

# The space flag is excluded on purpose: "over 65% of" would otherwise read as a
# specifier. See apply_translation.py for the same reasoning.
FMT = re.compile(r'%[-+#0]*\d*\.?\d*[diouxXeEfgGcsp]')


def read_words(path):
    """Split into [id, text, terminator] rows.

    This file is CRLF while the Lua tables are bare LF, so the terminator is
    carried per line rather than assumed -- rewriting it would change every
    line of the file for no reason.
    """
    rows = []
    raw = path.read_bytes().decode('utf-8')     # keeps CR bytes as-is
    for line in raw.splitlines(keepends=True):
        body = line.rstrip('\r\n')
        end = line[len(body):]
        if ',' in body and not body.startswith(';'):
            num, text = body.split(',', 1)
            if num.strip().isdigit():
                rows.append([num, text, end])
                continue
        rows.append([None, body, end])
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True)
    ap.add_argument('--tsv', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()

    rows = read_words(Path(a.base))
    by_id = {r[0]: r for r in rows if r[0] is not None}

    errors, done, blank = [], 0, 0
    with open(a.tsv, encoding='utf-8', newline='') as f:
        for i, row in enumerate(csv.DictReader(f, delimiter='\t'), start=2):
            key = row['key'].strip()
            en = json.loads(row['en_json'])
            ru_raw = row['ru_json'].strip()
            if not ru_raw or json.loads(ru_raw) == '':
                blank += 1
                continue
            ru = json.loads(ru_raw)
            if key not in by_id:
                errors.append('строка %d [%s]: такого номера нет' % (i, key))
                continue
            cur = by_id[key][1]
            if cur != en:
                errors.append('строка %d [%s]: оригинал изменился\n    файл: %r\n    tsv:  %r'
                              % (i, key, cur, en))
                continue
            if FMT.findall(en) != FMT.findall(ru):
                errors.append('строка %d [%s]: спецификаторы разошлись: %s -> %s'
                              % (i, key, FMT.findall(en), FMT.findall(ru)))
                continue
            if en.count('\\n') != ru.count('\\n'):
                errors.append('строка %d [%s]: переводов строк %d -> %d'
                              % (i, key, en.count('\\n'), ru.count('\\n')))
                continue
            by_id[key][1] = ru
            done += 1

    if errors:
        print('ОТКАЗ -- %d ошибок:' % len(errors))
        for e in errors:
            print('  ' + e)
        return 1

    out = []
    for num, text, end in rows:
        out.append((('%s,%s' % (num, text)) if num is not None else text) + end)
    Path(a.out).write_bytes(''.join(out).encode('utf-8'))
    print('переведено строк: %d, пропущено пустых: %d' % (done, blank))
    print('всего строк сохранено: %d -> %s' % (len(rows), a.out))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
