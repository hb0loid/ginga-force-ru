"""Synchronize every visible cinema string with the shared review table."""
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import tsvfile

ALL = ROOT / 'review/all.tsv'
JA = ROOT / 'review/ja.tsv'
HEAD = ['file', 'key', 'en', 'ru', 'ru_ja', 'final', 'note']
ADD = re.compile(r'addString\([^,\n]+,\s*(?:\[\[(.*?)\]\]|"((?:\\.|[^"])*)")', re.S)
OPENING = re.compile(
    r'cinema_sequence_item\.FontName\s*=\s*_T\(\[\[(J4Opening(?:Role|Body))\]\]\)'
    r'\s*\r?\n\s*cinema_sequence_item\.Name\s*=\s*_T\(\[\[(.*?)\]\]\)', re.S)


def term_map():
    with open(ROOT / 'translations/ru/cinema_terms.tsv', encoding='utf-8', newline='') as f:
        return {r['en']: r['ru'] for r in csv.DictReader(f, delimiter='\t')}


def add_strings(path):
    text = path.read_text(encoding='utf-8-sig')
    return [(m.group(1) if m.group(1) is not None else m.group(2)) for m in ADD.finditer(text)]


def opening_strings(path):
    return OPENING.findall(path.read_text(encoding='utf-8-sig'))


def counterpart(path, language):
    return path.with_name(path.name.replace('_en-US.lua', '_' + language + '.lua'))


def rhythm_map(path):
    if not path.exists():
        return {}
    with path.open(encoding='utf-8', newline='') as f:
        return {row['key']: row.get('rhythm', '')
                for row in csv.DictReader(f, delimiter='\t')}


def main():
    old = tsvfile.read(ALL)
    old_ja = tsvfile.read(JA)
    cinema = {'intro', 'intro_song', 'outro', 'outro_song', 'epilogue',
              'epilogue_easy', 'epilogue_normal', 'epilogue_hard'}
    rows = [r for r in old if r.get('file') not in cinema]
    by_key = {(r.get('file'), r.get('key')): r for r in old}
    by_text = {}
    for r in old:
        if r.get('file') in cinema and r.get('en'):
            by_text.setdefault(r['en'], r)
    known = term_map()
    cinema_ja = []

    def append(group, key, en, ru_ja, note):
        previous = by_key.get((group, key)) or by_text.get(en, {})
        ru = previous.get('ru') or known.get(en) or en
        rows.append({'file': group, 'key': key, 'en': en, 'ru': ru,
                     'ru_ja': '',
                     'final': previous.get('final', ''), 'note': note})
        if ru_ja:
            cinema_ja.append({'key': key, 'ja': ru_ja})

    opening_dir = ROOT / 'source_text/files/J4Opening/Scripts/J4/Cinema'
    opening_en = opening_dir / 'J4Opening_en-US.lua'
    en_items = opening_strings(opening_en)
    for n, (font, en) in enumerate(en_items, 1):
        # The Japanese cut contains an extra credit card, so positional pairing
        # would show the wrong source beside several English entries.
        append('intro', 'cinema.intro.J4Opening.%03d' % n, en, '',
               'J4Opening_en-US.lua · %s' % font)

    opening_rhythm = rhythm_map(ROOT / 'translations/ru/opening_song_rhythm.tsv')
    with open(ROOT / 'translations/ru/opening_song_subtitles.tsv', encoding='utf-8', newline='') as f:
        for item in csv.DictReader(f, delimiter='\t'):
            append('intro_song', item['key'], item['en'], item['ja'],
                   'Песня интро · tick %s + %s · J4ShopPrice · x 960 y 992 · ритм %s' %
                   (item['start_tick'], item['duration_tick'], opening_rhythm.get(item['key'], '')))
            row = rows[-1]
            if not row.get('final'):
                row['ru'] = item['ru']

    credits_rhythm = rhythm_map(ROOT / 'translations/ru/credits_song_rhythm.tsv')
    with open(ROOT / 'translations/ru/credits_song_subtitles.tsv', encoding='utf-8', newline='') as f:
        for item in csv.DictReader(f, delimiter='\t'):
            append('outro_song', item['key'], item['en'], item['ja'],
                   'Песня финальных титров · tick %s + %s · J4ShopPrice · x 440 y 64/116 · ритм %s' %
                   (item['start_tick'], item['duration_tick'], credits_rhythm.get(item['key'], '')))
            row = rows[-1]
            if not row.get('final'):
                row['ru'] = item['ru']

    credits_dir = ROOT / 'source_text/files/J4Credits/Scripts/J4/Cinema'
    for path in sorted(credits_dir.glob('*_en-US.lua')):
        en_items = add_strings(path)
        ja_path = counterpart(path, 'ja-JP')
        ja_items = add_strings(ja_path) if ja_path.exists() else []
        stem = path.name.removesuffix('_en-US.lua')
        for n, en in enumerate(en_items, 1):
            ja = ja_items[n - 1] if n <= len(ja_items) else ''
            append('outro', 'cinema.outro.%s.%03d' % (stem, n), en, ja, path.name)

    source = ROOT / 'source_text/files/J4EndingMonologue/Scripts/J4/Cinema'
    translated = ROOT / 'translations/ru'
    for difficulty in ('Easy', 'Normal', 'Hard'):
        name = 'J4EndingMonologue_%s_en-US.lua' % difficulty
        en_items = add_strings(source / name)
        ja_items = add_strings(source / name.replace('_en-US', '_ja-JP'))
        ru_items = add_strings(translated / name)
        if len(en_items) != len(ru_items):
            raise SystemExit('%s: original=%d, translation=%d' % (name, len(en_items), len(ru_items)))
        group = 'epilogue_' + difficulty.lower()
        for n, (en, ru) in enumerate(zip(en_items, ru_items), 1):
            key = 'cinema.epilogue.%s.%03d' % (difficulty.lower(), n)
            previous = by_key.get((group, key)) or by_key.get(('epilogue', key)) or by_text.get(en, {})
            rows.append({'file': group, 'key': key, 'en': en, 'ru': previous.get('ru') or ru,
                         'ru_ja': '',
                         'final': previous.get('final', ''), 'note': name})
            if n <= len(ja_items) and ja_items[n - 1]:
                cinema_ja.append({'key': key, 'ja': ja_items[n - 1]})

    tsvfile.write(ALL, HEAD, rows)
    ja_rows = [r for r in old_ja if not r.get('key', '').startswith('cinema.')]
    tsvfile.write(JA, ['key', 'ja'], ja_rows + cinema_ja)
    groups = ('intro', 'intro_song', 'epilogue_easy', 'epilogue_normal',
              'epilogue_hard', 'outro', 'outro_song')
    print('cinema rows:', ', '.join('%s=%d' % (g, sum(r.get('file') == g for r in rows)) for g in groups))


if __name__ == '__main__':
    main()
