"""Apply hand-checked corrections to the clip <-> line mapping.

Every entry below was settled by listening (Whisper, review/heard.tsv) and
reading the scenario side by side; check_alignment.py is what found them.
Rows not listed are left exactly as they are, including the user's `voiced`
marks and Russian text.

    py -3.11 tools/fix_alignment.py
"""
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import tsvfile

# cue -> keys it really reads (space separated). '' = no line in the scenario.
REMAP = {
    # A05-A07: a false merge pushed every Alex line one step forward.
    'A05-07-AL': 'A06-06-AL',
    'A05-08-AL': 'A06-07-AL',
    'A06-03-AL': 'A07-01-AL',
    'A06-04-AL': 'A07-03-AL',
    # B04: cues 08 and 09 both exist, nothing is merged.
    'B04-08-AL': 'B04-08-AL',
    'B04-09-AL': 'B04-09-AL',
    # C07: same story, three Garna lines over three clips.
    'C07-02-GH': 'C11-03-GH',
    'C07-03-GH': 'C11-04-GH',
    'C07-04-GH': 'C11-05-GH',
    # I08-I16: scenes I12/I13 and I14/I15 are duplicated in the script (two
    # branches of the same fight, same words); the clips exist once. Keep one
    # branch per clip, the other branch is noted as sharing it.
    'I08-01-MA': 'I08-01-MA',
    'I09-01-MA': 'I09-01-MA',
    'I09-02-AL': 'I09-02-AL',
    'I09-04-MA': 'I10-01-MA',
    'I10-01-MA': 'I11-01-MA',
    'I10-03-AL': 'I11-03-AL',
    'I12-09-MA': 'I14-09-MA',
    'I12-10-MA': 'I14-10-MA',
    'I12-11-AL': 'I14-11-AL',
    'I12-12-MA': 'I14-12-MA',
    'I12-13-AL': 'I14-14-AL',
    'I12-14-AL': 'I14-15-AL',
    'I12-15-MA': 'I14-16-MA',
    'I12-17-AL': 'I14-18-AL',
    'I13-01-MA': 'I16-01-MA',
    'I13-02-AL': 'I16-02-AL',
    'I13-03-AL': 'I16-03-AL',
    'I13-04-MA': 'I16-04-MA',
    'I13-06-MA': 'I16-06-MA',
    'I13-07-MA': 'I16-07-MA',
    'I13-08-MA': 'I16-08-MA',
    # Z03/Z06/Z07: the real Z06 clips were left without text while menu
    # voices (Z90-Z94) and death cries (Z97) got the Z06/Z07 lines.
    'Z03-05-VI': 'Z03-05-VI',
    'Z03-06-VI': 'Z03-06-VI',
    'Z03-31-AL': 'Z03-31-AL',
    'Z06-01-AL': 'Z06-03-AL',
    'Z06-02-MA': 'Z06-04-MA',
    'Z06-03-MA': 'Z06-05-MA',
    'Z06-04-SP': 'Z06-06-SP',
    'Z06-05-SP': 'Z06-07-SP',
    'Z06-06-AL': 'Z06-08-AL',
    'Z06-07-MA': 'Z06-09-MA',
    'Z06-08-MA': 'Z06-10-MA',
    'Z06-09-AL': 'Z06-11-AL',
    'Z07-01-VI': 'Z07-01-VI',
    'Z07-02-VI': 'Z07-02-VI',
    'Z90-12-VI': '', 'Z91-01-AL': '', 'Z91-02-MA': '', 'Z91-13-SP': '',
    'Z92-13-SP': '', 'Z93-01-AL': '', 'Z93-02-MA': '', 'Z94-02-MA': '',
    'Z97-01-AL': '', 'Z97-12-VI': '',
}

# Lines whose clip is shared with another line (duplicate branch), so the
# review page can say so instead of "no recording".
SHARED = {
    'I12-01-AL': 'I13-01-AL', 'I12-02-VI': 'I13-02-VI', 'I12-03-AL': 'I13-03-AL',
    'I12-05-MA': 'I13-05-MA', 'I12-06-MA': 'I13-06-MA', 'I12-07-MA': 'I13-07-MA',
    'I12-08-MA': 'I13-08-MA', 'I12-09-AL': 'I13-09-AL', 'I12-11-MA': 'I14-08-MA',
    'I12-12-MA': 'I14-09-MA', 'I12-13-MA': 'I14-10-MA', 'I12-14-AL': 'I14-11-AL',
    'I15-01-AL': 'I14-01-AL', 'I15-02-VI': 'I14-02-VI', 'I15-03-AL': 'I14-03-AL',
    'I15-04-MA': 'I14-04-MA', 'I15-05-MA': 'I14-05-MA', 'I15-06-AL': 'I14-06-AL',
    'I15-08-MA': 'I13-11-MA', 'I15-09-MA': 'I13-12-MA', 'I15-10-AL': 'I13-13-AL',
    'I15-12-MA': 'I14-12-MA', 'I15-14-AL': 'I14-14-AL', 'I15-15-AL': 'I14-15-AL',
    'I15-16-MA': 'I14-16-MA', 'I15-18-AL': 'I14-18-AL',
}

# Where the game uses the text-less clips (strings next to the cue names in
# the executable) -- shown as the note of such rows.
ORPHAN_NOTE = {
    'Z90': 'заставка: название игры (каждый персонаж)',
    'Z91': 'главное меню: «Режим истории»',
    'Z92': 'главное меню: «Score Attack»',
    'Z93': 'главное меню: «Галерея»',
    'Z94': 'главное меню: «Настройки»',
    'Z95': 'магазин',
    'Z96': 'итоги главы: открыт тренировочный симулятор',
    'Z97': 'крик при гибели (каждый персонаж)',
    'Z98': 'итог этапа: реакция пилота',
    'Z80': 'монолог концовки, субтитров в игре нет',
}

# Draft Russian for whole sets where every clip says the same thing.
ORPHAN_DRAFT = {
    'Z90': 'Гинга Форс!', 'Z91': 'Режим истории.', 'Z92': 'Игра на счёт.',
    'Z93': 'Галерея.', 'Z94': 'Настройки.', 'Z97': 'А-а-а!',
}

NL = '\n'


def main():
    ja = {r['key'].lstrip('#'): r['ja'] for r in tsvfile.read(ROOT / 'review/ja.tsv')}
    heard = {r['cue']: r['heard'] for r in tsvfile.read(ROOT / 'review/heard.tsv')}
    orphans = {}
    if (ROOT / 'review/orphans.tsv').exists():
        orphans = {r['cue']: r for r in tsvfile.read(ROOT / 'review/orphans.tsv')}
    en, ru = {}, {}
    for r in tsvfile.read(ROOT / 'review/all.tsv'):
        k = r['key'].lstrip('#')
        en[k] = r['en']
        ru[k] = r['final'] or r['ru_ja'] or r['ru']

    def join(src, ks):
        return NL.join(src.get(k, '') for k in ks)

    changed = 0
    for chap in 'ABCDEFGHIZ':
        p = ROOT / ('review/voices_%s.tsv' % chap)
        rows = tsvfile.read(p)
        head = list(rows[0].keys())
        by_key = {}
        for r in rows:
            for k in (r['keys'] or '').split():
                by_key[k] = r
        touched = False
        for r in rows:
            c = r['cue']
            if c in REMAP:
                ks = REMAP[c].split()
                if ks != (r['keys'] or '').split():
                    changed += 1
                touched = True
                r['keys'] = ' '.join(ks)
                r['lines'] = str(len(ks))
                r['expect_sec'] = ''
                if ks:
                    r['scene'], r['char'] = ks[0][:3], ks[0][-2:]
                    r['ja'], r['en'], r['ru'] = join(ja, ks), join(en, ks), join(ru, ks)
                    if len(ks) > 1:
                        r['status'] = 'склеено'
                        r['note'] = ('одна запись читает %d реплики подряд — '
                                     'озвучивать их надо одним файлом' % len(ks))
                    else:
                        r['status'], r['note'] = 'ok', 'сверено на слух'
                else:
                    r['scene'], r['char'] = c[:3], c[-2:]
                    r['ja'], r['en'], r['ru'] = heard.get(c, ''), '', ''
                    if c[:3] == 'Z90':
                        r['ja'] = 'ギンガフォース'
                    r.setdefault('ru_draft', '')
                    if not r['ru_draft']:
                        r['ru_draft'] = ORPHAN_DRAFT.get(c[:3], '')
                    r['status'] = 'без текста'
                    r['note'] = ORPHAN_NOTE.get(c[:3], 'клип есть, реплики в сценарии нет')
            elif not (r['keys'] or '').strip():
                o = orphans.get(c)
                # пустой ja_heard в orphans.tsv -- решение (тишина), а не пропуск
                new_ja = o['ja_heard'] if o else heard.get(c, '')
                new_note = ORPHAN_NOTE.get(c[:3], r['note'])
                if o and o.get('note'):
                    new_note = o['note']
                if r['ja'] != new_ja or r['note'] != new_note:
                    touched = True
                r['ja'], r['note'] = new_ja, new_note
                r.setdefault('ru_draft', '')
                if not r['ru_draft']:
                    r['ru_draft'] = (o and o.get('ru')) or ORPHAN_DRAFT.get(c[:3], '')
        if chap == 'I':
            # по ключам после правки, а не до неё
            by_key = {}
            for r in rows:
                for k in (r['keys'] or '').split():
                    by_key[k] = r
            for k, other in SHARED.items():
                if k in by_key:
                    continue
                v = by_key.get(other)
                rows.append({'n': str(len(rows) + 1), 'scene': k[:3], 'char': k[-2:],
                             'keys': k, 'cue': '', 'lines': '1', 'sec': '',
                             'expect_sec': '', 'ja': ja.get(k, ''), 'en': en.get(k, ''),
                             'ru': ru.get(k, ''), 'wav': '', 'voiced': '', 'ru_draft': '',
                             'status': 'дубль',
                             'note': 'та же запись, что у %s (вторая ветка боя)'
                                     % (v['cue'] if v else other)})
                touched = True
        if touched:
            tsvfile.write(p, head, rows)
            print('voices_%s.tsv переписан' % chap)
    print('исправлено сопоставлений:', changed)


if __name__ == '__main__':
    raise SystemExit(main())
