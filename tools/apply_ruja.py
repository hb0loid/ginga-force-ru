"""Merge a Japanese-based draft into the ru_ja column of review/all.tsv.

Keeps the English-based draft in `ru` untouched: where the two disagree the
disagreement is worth seeing, and the English text of this game is itself a
fairly free translation.

Refuses a batch whose keys are unknown, and refuses to touch `final` -- the
reviewer's own text is never overwritten from here.

    python tools/apply_ruja.py --batch <файл.tsv>
"""
import argparse
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import tsvfile

HEAD = ['file', 'key', 'en', 'ru', 'ru_ja', 'final', 'note']


def copy_identical(table, ja_path):
    """Заполнить ru_ja там, где японский оригинал дословно равен английскому.

    Таких строк 227: это латинские надписи вроде MAX, LV и PARTS SHOP, которые
    в японской версии написаны ровно так же. Источник один и тот же, поэтому и
    перевод один -- переписывать его заново значило бы получить то же самое.
    """
    rows = tsvfile.read(table)
    ja = {r['key']: r['ja'] for r in tsvfile.read(ja_path)}
    n = 0
    for r in rows:
        if (r.get('ru_ja') or '').strip():
            continue
        src = (ja.get(r['key']) or '').strip()
        if src and src == (r.get('en') or '').strip() and (r.get('ru') or '').strip():
            r['ru_ja'] = r['ru']
            n += 1
    tsvfile.write(table, HEAD, rows)
    total = sum(1 for r in rows if (r.get('ru_ja') or '').strip())
    print('перенесено из английского черновика: %d' % n)
    print('всего с японским черновиком: %d из %d' % (total, len(rows)))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--batch')
    ap.add_argument('--copy-identical', action='store_true',
                    help='заполнить строки, где японский дословно равен английскому')
    ap.add_argument('--table', default=str(ROOT / 'review/all.tsv'))
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()

    table = Path(a.table)
    if a.copy_identical:
        return copy_identical(table, ROOT / 'review/ja.tsv')
    if not a.batch:
        raise SystemExit('нужен --batch или --copy-identical')
    rows = tsvfile.read(table)
    by_key = {}
    for r in rows:
        by_key.setdefault(r['key'], r)

    batch = tsvfile.read(Path(a.batch))
    unknown = [b['key'] for b in batch if b['key'] not in by_key]
    if unknown:
        raise SystemExit('нет таких ключей в таблице: %s' % ' '.join(unknown[:8]))

    written, same = 0, 0
    for b in batch:
        text = (b.get('ru_ja') or '').strip()
        if not text:
            continue
        r = by_key[b['key']]
        if (r.get('ru_ja') or '') == text:
            same += 1
            continue
        r['ru_ja'] = text
        written += 1

    if a.dry_run:
        print('проверка: записалось бы %d, уже совпадает %d' % (written, same))
        return 0

    for r in rows:
        r.setdefault('ru_ja', '')
    tsvfile.write(table, HEAD, rows)
    total = sum(1 for r in rows if (r.get('ru_ja') or '').strip())
    print('записано строк: %d (уже совпадало %d)' % (written, same))
    print('всего с японским черновиком: %d из %d' % (total, len(rows)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
