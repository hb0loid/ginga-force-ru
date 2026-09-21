"""Read-only release guard for editor ownership and localization sources."""

import csv
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ERRORS = []


def fail(message):
    ERRORS.append(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def check_review():
    path = ROOT / 'review/all.tsv'
    with path.open(encoding='utf-8', newline='') as f:
        rows = list(csv.DictReader(f, delimiter='\t'))
    keys = [r['key'] for r in rows]
    duplicates = [k for k, n in Counter(keys).items() if n > 1]
    if duplicates:
        fail('duplicate review keys: ' + ', '.join(duplicates[:10]))
    expected = {
        'intro': 37, 'intro_song': 12, 'outro': 147, 'outro_song': 12,
        'epilogue_easy': 12, 'epilogue_normal': 12, 'epilogue_hard': 12,
    }
    counts = Counter(r['file'] for r in rows)
    for group, count in expected.items():
        if counts[group] != count:
            fail(f'review group {group}: expected {count}, got {counts[group]}')
    for row in rows:
        if row['file'] in ('intro_song', 'outro_song'):
            note = row.get('note', '')
            if 'J4ShopPrice' not in note or 'ритм ' not in note:
                fail('song metadata missing: ' + row['key'])


def check_credits_template():
    path = ROOT / 'translations/ru/J4Credits/Scripts/J4/Cinema/J4Credits_PC_en-US.lua'
    text = path.read_text(encoding='utf-8-sig')
    for name in ('ROLE_FONT', 'CAST_ROLE_FONT', 'NAME_FONT', 'PARTY_FONT'):
        match = re.search(rf'^\s*{name}\s*=\s*"([^"]+)"', text, re.M)
        if not match or match.group(1) != 'J4EndingCreditsBody':
            fail(f'{name} must use J4EndingCreditsBody')
    if not (ROOT / 'fonts/projects/J4EndingCreditsBody.json').exists():
        fail('J4EndingCreditsBody font project is missing')


def check_ownership():
    projects = {p.stem.lower() for p in (ROOT / 'fonts/projects').glob('*.json')}
    for png in (ROOT / 'textures/ru').rglob('*.png'):
        relative = png.relative_to(ROOT / 'textures/ru').as_posix().lower()
        if '/fonts/' not in '/' + relative:
            continue
        stem = png.name.lower().removesuffix('.dds.png').removesuffix('.png')
        stem = stem.removesuffix('@3x')
        if stem in projects:
            fail(f'double-owned font atlas: {png.relative_to(ROOT)}')


def check_installer_manifest():
    source = (ROOT / 'installer/Program.cs').read_text(encoding='utf-8')
    targets = dict(re.findall(r'new\("([^"]+\.sfa)",\s*"[0-9A-F]{64}",\s*"([0-9A-F]{64})"\)', source))
    outputs = {
        'data.sfa': ROOT / 'build/text_installer/data.sfa',
        'common.sfa': ROOT / 'build/font_installer/common.sfa',
        'J4Credits.sfa': ROOT / 'build/text_installer/J4Credits.sfa',
        'J4EndingMonologue.sfa': ROOT / 'build/text_installer/J4EndingMonologue.sfa',
        'J4Opening.sfa': ROOT / 'build/text_installer/J4Opening.sfa',
        'stage_b.sfa': ROOT / 'build/textures_archives/stage_b.sfa',
    }
    for name, path in outputs.items():
        if path.exists() and targets.get(name) != sha(path):
            fail(f'installer target hash is stale: {name}')


def main():
    check_review()
    check_credits_template()
    check_ownership()
    check_installer_manifest()
    if ERRORS:
        print('RELEASE AUDIT FAILED')
        for error in ERRORS:
            print('  - ' + error)
        return 1
    print('release audit: OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
