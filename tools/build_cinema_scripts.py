"""Build translated cinema Lua files from immutable originals and reviewed rows."""
import re
import sys
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / 'source_text/files'
OUT = ROOT / 'build/cinema_scripts'
sys.path.insert(0, str(ROOT / 'tools'))
import tsvfile

ADD = re.compile(r'(addString\([^,\n]+,\s*)(?:\[\[(.*?)\]\]|"((?:\\.|[^"])*)")', re.S)
OPENING = re.compile(
    r'(cinema_sequence_item\.FontName\s*=\s*_T\(\[\[(J4Opening(?:Role|Body))\]\]\)'
    r'\s*\r?\n\s*cinema_sequence_item\.Name\s*=\s*_T\(\[\[)(.*?)(\]\]\))', re.S)
MULTILINE_ADD = re.compile(
    r'^(?P<indent>[ \t]*)(?P<manual>manual_item\s*=\s*)?'
    r'addString\((?P<step>[^,\r\n]+),\s*\[\['
    r'(?P<text>(?:(?!\]\]).)*\n(?:(?!\]\]).)*)\]\]\)', re.M | re.S)
CREDITS_SETTINGS = ('DURATION_MULTIPLIER', 'ROLE_FONT', 'CAST_ROLE_FONT',
                    'NAME_FONT', 'PARTY_FONT')


def reviewed():
    return {r['key']: ((r.get('final') or '').strip() or r['ru'])
            for r in tsvfile.read(ROOT / 'review/all.tsv') if r.get('key', '').startswith('cinema.')}


def opening_song_rows(rows):
    path = ROOT / 'translations/ru/opening_song_subtitles.tsv'
    with path.open(encoding='utf-8', newline='') as f:
        source = list(csv.DictReader(f, delimiter='\t'))
    for item in source:
        item['text'] = rows.get(item['key'], item['ru']).strip()
    return source


def credits_song_rows(rows):
    path = ROOT / 'translations/ru/credits_song_subtitles.tsv'
    with path.open(encoding='utf-8', newline='') as f:
        source = list(csv.DictReader(f, delimiter='\t'))
    for item in source:
        item['text'] = rows.get(item['key'], item['ru']).strip()
    return source


def opening_song_commands(rows):
    blocks = []
    for item in opening_song_rows(rows):
        text = item['text'].replace(']]', '] ]')
        blocks.append('''
cinema_sequence_item = CCinemaTextCommand(1, {start}, {duration})
cinema_sequence_item.LocalizationMode = CinemaTextLocalizationMode.Auto
cinema_sequence_item.FontName = _T([[J4ShopPrice]])
cinema_sequence_item.Name = _T([[{text}]])
cinema_sequence_item.Position = Point2f(960.000000, 992.000000)
cinema_sequence_item.Pivot = Point2f(0.500000, 0.500000)
cinema_sequence_item.Color = Color4f(1.000000, 1.000000, 1.000000, 1.000000)
cinema_sequence_item.BlendMode = CBrush.BC_BLEND
cinema_sequence:Add(cinema_sequence_item)
'''.format(start=item['start_tick'], duration=item['duration_tick'], text=text))
    return ''.join(blocks)


def credits_song_commands(rows):
    blocks = []
    for item in credits_song_rows(rows):
        lines = [line.strip() for line in item['text'].replace('\\n', '\n').splitlines() if line.strip()]
        if len(lines) > 2:
            raise SystemExit('%s: credits subtitle has more than two lines' % item['key'])
        for line_index, line in enumerate(lines):
            line = line.replace(']]', '] ]')
            blocks.append('''
cinema_sequence_item = CCinemaTextCommand({layer}, {start}, {duration})
cinema_sequence_item.LocalizationMode = CinemaTextLocalizationMode.Auto
cinema_sequence_item.FontName = _T([[J4ShopPrice]])
cinema_sequence_item.Name = _T([[{text}]])
cinema_sequence_item.Position = Point2f(440.000000, {y}.000000)
cinema_sequence_item.Pivot = Point2f(0.500000, 0.500000)
cinema_sequence_item.Color = Color4f(1.000000, 1.000000, 1.000000, 1.000000)
cinema_sequence_item.BlendMode = CBrush.BC_BLEND
cinema_sequence:Add(cinema_sequence_item)
'''.format(layer=55 + line_index, start=item['start_tick'],
           duration=item['duration_tick'], y=64 + line_index * 52, text=line))
    return ''.join(blocks)


def read(path):
    raw = path.read_bytes()
    bom = raw.startswith(b'\xef\xbb\xbf')
    return (raw[3:] if bom else raw).decode('utf-8'), bom


def write(path, text, bom):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode('utf-8')
    path.write_bytes((b'\xef\xbb\xbf' if bom else b'') + data)


def apply_lua_settings(text, template, names):
    """Copy explicit presentation settings without changing string order."""
    for name in names:
        found = re.search(r'(?m)^\s*' + re.escape(name) + r'\s*=\s*(.+?)\s*$', template)
        if not found:
            raise SystemExit('credits template has no setting %s' % name)
        pattern = re.compile(r'(?m)^(\s*' + re.escape(name) + r'\s*=\s*).+?$')
        text, count = pattern.subn(lambda m: m.group(1) + found.group(1), text, count=1)
        if count != 1:
            raise SystemExit('credits source has no unique setting %s' % name)
    return text


def build_opening(rows):
    src = SOURCE / 'J4Opening/Scripts/J4/Cinema/J4Opening_en-US.lua'
    dst = OUT / 'J4Opening/Scripts/J4/Cinema' / src.name
    text, bom = read(src)
    index = 0

    def replace(match):
        nonlocal index
        index += 1
        key = 'cinema.intro.J4Opening.%03d' % index
        value = rows.get(key, match.group(3))
        prefix = match.group(1).replace('[[' + match.group(2) + ']]', '[[J4ShopPrice]]')
        return prefix + value + match.group(4)

    text = OPENING.sub(replace, text)
    text = text.rstrip() + '\n\n-- Russian opening-song subtitles. Generated from opening_song_subtitles.tsv.\n'
    text += opening_song_commands(rows)
    write(dst, text, bom)
    print('J4Opening: %d reviewed credit command(s), 12 song subtitle command(s)' % index)


def replace_add_strings(text, key_prefix, rows):
    index = 0

    def replace(match):
        nonlocal index
        index += 1
        old = match.group(2) if match.group(2) is not None else match.group(3)
        value = rows.get('%s.%03d' % (key_prefix, index), old)
        if match.group(2) is not None:
            # The browser stores line breaks as the two characters ``\n`` so
            # the tab-separated table remains one physical line per record.
            # Lua long strings can safely contain the real newline the game
            # renderer expects.
            return match.group(1) + '[[' + value.replace('\\n', '\n') + ']]'
        return match.group(1) + '"' + value.replace('"', '\\"') + '"'

    return ADD.sub(replace, text), index


def expand_monologue_line_breaks(text):
    """Turn visual line breaks into separate scrolling text commands."""
    expanded = 0

    def replace(match):
        nonlocal expanded
        parts = [part.strip() for part in match.group('text').splitlines() if part.strip()]
        if len(parts) < 2:
            return match.group(0)
        expanded += len(parts) - 1
        indent = match.group('indent')
        step = match.group('step').strip()
        if not match.group('manual'):
            return '\n'.join('%saddString(%s, [[%s]])' % (indent, step, part)
                             for part in parts)

        lines = []
        for part in parts[:-1]:
            lines.extend([
                '%smanual_item = addString(%s, [[%s]])' % (indent, step, part),
                '%smanual_item.PosRatio = fix_pos_ratio' % indent,
                '%smanual_item.CustomDurationSec = ITEM_DURATION_IN_SEC * (fix_pos_ratio + fix_duration_ratio)' % indent,
                '%sfix_pos_ratio = fix_pos_ratio - (%s / ITEM_DURATION_IN_SEC)' % (indent, step),
                '',
            ])
        lines.append('%smanual_item = addString(%s, [[%s]])' % (indent, step, parts[-1]))
        return '\n'.join(lines)

    return MULTILINE_ADD.sub(replace, text), expanded


def build_credits(rows):
    src = SOURCE / 'J4Credits/Scripts/J4/Cinema'
    templates = ROOT / 'translations/ru/J4Credits/Scripts/J4/Cinema'
    dst = OUT / 'J4Credits/Scripts/J4/Cinema'
    total = 0
    made = 0
    for path in sorted(src.glob('*_en-US.lua')):
        template = templates / path.name
        text, bom = read(path)
        if template.exists():
            template_text, _ = read(template)
            text = apply_lua_settings(text, template_text, CREDITS_SETTINGS)
        stem = path.name.removesuffix('_en-US.lua')
        text, count = replace_add_strings(text, 'cinema.outro.' + stem, rows)
        if path.name == 'J4Credits_Base_en-US.lua':
            marker = 'cinema_sequence:AddTrack(CinemaSequenceItemTypeIndex.SoundEffect)'
            if marker not in text:
                raise SystemExit('J4Credits base track marker not found')
            text = text.replace(marker, marker + '\n' +
                                'cinema_sequence:AddTrack(CinemaSequenceItemTypeIndex.Text)\n' +
                                'cinema_sequence:AddTrack(CinemaSequenceItemTypeIndex.Text)', 1)
        if path.name == 'J4Credits_PC_en-US.lua':
            text = text.rstrip() + '\n\n-- Russian ending-song subtitles. Generated from credits_song_subtitles.tsv.\n'
            text += credits_song_commands(rows)
        write(dst / path.name, text, bom)
        made += 1
        total += count
    print('J4Credits: %d script(s), %d reviewed string(s)' % (made, total))


def build_monologue(rows):
    dst = OUT / 'J4EndingMonologue/Scripts/J4/Cinema'
    made = 0
    total = 0
    for difficulty in ('Easy', 'Normal', 'Hard'):
        name = 'J4EndingMonologue_%s_en-US.lua' % difficulty
        path = ROOT / 'translations/ru' / name
        text, bom = read(path)
        text, count = replace_add_strings(text, 'cinema.epilogue.' + difficulty.lower(), rows)
        text, expanded = expand_monologue_line_breaks(text)
        write(dst / name, text, bom)
        made += 1
        total += count
        if expanded:
            print('  %s: %d visual line break(s)' % (name, expanded))
    print('J4EndingMonologue: %d script(s), %d reviewed string(s)' % (made, total))


if __name__ == '__main__':
    values = reviewed()
    build_opening(values)
    build_credits(values)
    build_monologue(values)
