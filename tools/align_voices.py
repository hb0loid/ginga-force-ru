"""Match scenario lines to the voice clips that speak them.

The two numbering schemes do not agree: a scene's text keys and its cue names
are both sparse subsets of 01..NN and drift apart within a few lines, so
`#A01-07-BR` is not the clip `A01-07-BR`. What does hold is the ORDER -- read
the chapter's text keys in order and its cues in order and the speaker
sequences are nearly identical (127 vs 122 for chapter A), because the cues are
the same conversation with a handful of lines left unvoiced.

So the mapping is recovered by aligning the two sequences (Needleman-Wunsch)
with the speaker code as the letter. Two speakers never match across codes; a
line without a clip and a clip without a line both cost a gap. The result is
then checked against the audio: Japanese runs about 7.5 morae a second, so a
clip's length predicts how much text it should carry, and a clip far longer
than its line is one that swallowed the next line as well.

Writes review/voices_<chapter>.tsv, ordered as the scene plays.
"""
import argparse
import csv
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tsvfile

ROOT = Path(__file__).resolve().parent.parent
ENTRY = re.compile(r'\["#([^"]+)"\]\s*=\s*\[=\[(.*?)\]=\]', re.S)
CUE = re.compile(r'^([A-Z])(\d{2})-(\d{2})([a-z]?)-([A-Z]{2})$')

MATCH, GAP = 4.0, -3.0      # a wrong speaker is never worth pairing
SEC_PER_ERR = 1.2           # what one second of length mismatch costs
MAX_MERGE = 3               # how many lines one clip may carry


def order(name):
    m = CUE.match(name)
    return (m.group(2), m.group(3), m.group(4), m.group(5))


def load_lua(path):
    return dict(ENTRY.findall(path.read_text(encoding='utf-8')))


def morae(text):
    """Rough mora count: kana and kanji weigh one, small kana and marks zero."""
    n = 0
    for ch in text:
        if ch in '\n 　、。！？「」…・':
            continue
        if ch in 'ぁぃぅぇぉゃゅょっァィゥェォャュョッ':
            continue
        n += 2 if unicodedata.east_asian_width(ch) in 'WF' else 0.5
    return n / 2 + sum(1 for c in text if c in 'ーっッ') * 0.5


def align(text_keys, cues, expect, secs):
    """Align the two sequences. Returns [(list_of_keys, cue|None)].

    One clip may cover up to MAX_MERGE consecutive lines of the same speaker,
    which is how the game's long clips read a whole speech at once. A pairing
    scores by how well the clip's length matches the text it would carry, so
    length decides between two equally plausible speaker matches.
    """
    n, m = len(text_keys), len(cues)
    NEG = float('-inf')
    S = [[NEG] * (m + 1) for _ in range(n + 1)]
    back = [[None] * (m + 1) for _ in range(n + 1)]
    S[0][0] = 0.0
    for i in range(n + 1):
        for j in range(m + 1):
            if S[i][j] == NEG:
                continue
            base = S[i][j]
            if i < n and base + GAP > S[i + 1][j]:            # line with no clip
                S[i + 1][j] = base + GAP; back[i + 1][j] = (i, j, 0)
            if j < m and base + GAP > S[i][j + 1]:            # clip with no line
                S[i][j + 1] = base + GAP; back[i][j + 1] = (i, j, -1)
            if j < m:
                who = cues[j][-2:]
                for k in range(1, MAX_MERGE + 1):
                    if i + k > n or text_keys[i + k - 1][-2:] != who:
                        break
                    want = sum(expect[i:i + k])
                    sc = base + MATCH * k - SEC_PER_ERR * abs(secs[j] - want)
                    if sc > S[i + k][j + 1]:
                        S[i + k][j + 1] = sc; back[i + k][j + 1] = (i, j, k)
    out, i, j = [], n, m
    while (i, j) != (0, 0):
        pi, pj, k = back[i][j]
        if k == 0:
            out.append(([text_keys[i - 1]], None))
        elif k == -1:
            out.append(([], cues[j - 1]))
        else:
            out.append((text_keys[pi:i], cues[j - 1]))
        i, j = pi, pj
    return out[::-1]


def fit_rate(text_keys, cues, raw, secs):
    """Seconds per mora, fitted on the pairs a speaker-only pass agrees on.

    Guessing a speaking rate would bias every length check; the clips state the
    real one. Only runs where a single line faces a single clip are used, and
    the median keeps merged clips from dragging the estimate.
    """
    rough = align(text_keys, cues, [0.0] * len(raw), [0.0] * len(secs))
    r = [secs[cues.index(c)] / raw[text_keys.index(k[0])]
         for k, c in rough if c and len(k) == 1 and raw[text_keys.index(k[0])] > 2]
    r.sort()
    return r[len(r) // 2] if r else 0.13


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--chapter', default='A', help='stage letter, A = глава 1')
    ap.add_argument('--txt', default=str(ROOT / 'extracted/data_sfa/txt'))
    ap.add_argument('--voices', default=str(ROOT / 'extracted/voices'))
    ap.add_argument('--ru', default=str(ROOT / 'build/ru_final/scenario_en-US.lua'),
                    help='файл с русским текстом (установленный)')
    ap.add_argument('--out', default=None)
    ap.add_argument('--force', action='store_true',
                    help='переписать таблицу, даже если её правили вручную')
    a = ap.parse_args()

    txt = Path(a.txt)
    ja = load_lua(txt / 'scenario_ja-JP.lua')
    en = load_lua(txt / 'scenario_en-US.lua')
    ru = load_lua(Path(a.ru)) if Path(a.ru).exists() else {}

    rows = list(csv.DictReader(open(Path(a.voices) / 'voices.csv', encoding='utf-8')))
    clip = {r['cue']: r for r in rows}

    keys = sorted((k for k in ja if k.startswith(a.chapter) and CUE.match(k)), key=order)
    cues = sorted((r['cue'] for r in rows if r['cue'].startswith(a.chapter)), key=order)
    raw = [morae(ja[k]) for k in keys]
    secs = [float(clip[c]['seconds']) for c in cues]

    rate = fit_rate(keys, cues, raw, secs)
    expect = [x * rate for x in raw]
    pairs = align(keys, cues, expect, secs)

    out = Path(a.out) if a.out else ROOT / ('review/voices_%s.tsv' % a.chapter)
    out.parent.mkdir(parents=True, exist_ok=True)

    # what is already recorded survives a rebuild -- the table is regenerated
    # whenever the translation changes, and losing the voiced marks would mean
    # hunting through the folder to find out what is done
    keep = {}
    if out.exists() and not a.force:
        # Таблицы сверены на слух (tools/fix_alignment.py, review/heard.tsv);
        # автоматика ошибалась на склейках и ветках, переписывать её -- терять правки.
        print('%s уже есть и правилась вручную; --force, если правда нужно заново' % out)
        return 1
    if out.exists():
        for r in tsvfile.read(out):
            if r.get('voiced', '').strip():
                keep[r.get('cue') or r.get('keys', '')] = r['voiced']

    esc = lambda s: (s or '').replace('\t', ' ').replace('\r\n', '\n').replace('\n', '\\n')
    pos = {k: i for i, k in enumerate(keys)}
    tally = {'ok': 0, 'склеено': 0, 'проверить': 0, 'без озвучки': 0, 'без текста': 0}
    n = 0
    # One row per recording, never per line: a clip that reads three lines is one
    # take to voice, and three rows for it would invite three files where the
    # game wants one.
    with open(out, 'w', encoding='utf-8', newline='') as f:
        w = tsvfile.writer(f)
        w.writerow(['n', 'scene', 'char', 'keys', 'cue', 'lines', 'sec', 'expect_sec',
                    'ja', 'en', 'ru', 'wav', 'voiced', 'status', 'note'])
        for ks, c in pairs:
            r = clip.get(c) if c else None
            sec = float(r['seconds']) if r else 0.0
            want = sum(expect[pos[k]] for k in ks)
            n += 1
            if not ks:                                   # clip nobody says on screen
                status, note = 'без текста', 'клип есть, реплики в сценарии нет'
                tally[status] += 1
                w.writerow([n, c[:3], c[-2:], '', c, 0, '%.2f' % sec, '',
                            '', '', '', r['file'], keep.get(c, ''), status, note])
                continue
            if not c:
                status, note = 'без озвучки', 'реплика есть, оригинального клипа нет'
            elif len(ks) > 1:
                status = 'склеено'
                note = ('одна запись читает %d реплики подряд — озвучивать их '
                        'надо одним файлом' % len(ks))
            elif want and (sec > want * 1.7 + 0.8 or sec < want * 0.5 - 0.2):
                status = 'проверить'
                note = ('длительность не сходится: %.1f с против ожидаемых %.1f с'
                        % (sec, want))
            else:
                status, note = 'ok', ''
            tally[status] += 1
            join = lambda src: '\n'.join(src.get(k, '') for k in ks)
            w.writerow([n, ks[0][:3], ks[0][-2:], ' '.join(ks), c or '', len(ks),
                        '%.2f' % sec if r else '', '%.1f' % want if want else '',
                        esc(join(ja)), esc(join(en)), esc(join(ru)),
                        r['file'] if r else '',
                        keep.get(c or ' '.join(ks), ''), status, note])

    print('глава %s: реплик %d, клипов %d, строк в таблице %d'
          % (a.chapter, len(keys), len(cues), n))
    print('  темп речи в оригинале: %.2f с на мору' % rate)
    for k in ('ok', 'склеено', 'проверить', 'без озвучки', 'без текста'):
        print('  %-14s %d' % (k, tally[k]))
    print('записано %s' % out)


if __name__ == '__main__':
    raise SystemExit(main())
