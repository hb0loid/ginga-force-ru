"""Compare what Whisper heard in each clip with the scenario line it was given.

The alignment in review/voices_*.tsv was done by speaker order and duration,
which can slip by one line and stay plausible. Hearing the clip settles it.
For each row: similarity of the heard text to the assigned text; when it is
low, the best-matching line of the same speaker nearby is proposed.

    py -3.11 tools/check_alignment.py            # report only
    py -3.11 tools/check_alignment.py --min 0.45 # stricter

Nothing is written; fixes are applied by hand (or by fix_alignment.py) so a
scream that Whisper mishears does not silently rewrite a good row.
"""
import argparse
import glob
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import tsvfile

PUNCT = re.compile(r'[\s、。，．,.!！?？…・「」『』（）()「」―ー～〜\-–—"“”\'’:;：；]+')
KEYRE = re.compile(r'^([A-Z])(\d{2})-(\d{2})([a-z]?)-([A-Z]{2})$')


def norm(s):
    s = (s or '').replace('\n', '')
    s = PUNCT.sub('', s)
    # ぁぃぅぇぉ and small katakana are drawn-out sounds; drop them and the
    # repeated vowels so うおおぉぉー equals うおお.
    s = re.sub(r'[ぁぃぅぇぉゃゅょっァィゥェォャュョッ]', '', s)
    s = re.sub(r'(.)\1+', r'\1', s)
    return s


def sim(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def is_scream(s):
    return bool(re.fullmatch(r'[あぁいぃうぅえぇおぉアァイィウゥエェオォやゃヤャわわァ〜ーっッ！!…]*', norm(s) or 'x'))


def load():
    ja = {r['key'].lstrip('#'): r['ja'] for r in tsvfile.read(ROOT / 'review/ja.tsv')}
    heard = {r['cue']: r['heard'] for r in tsvfile.read(ROOT / 'review/heard.tsv')}
    tables = {}
    for p in sorted(glob.glob(str(ROOT / 'review/voices_*.tsv'))):
        tables[Path(p).name] = tsvfile.read(p)
    return ja, heard, tables


def candidates(ja, char, chapter, scene, span=3):
    out = []
    for k, v in ja.items():
        m = KEYRE.match(k)
        if not m or m.group(5) != char or m.group(1) != chapter:
            continue
        if abs(int(m.group(2)) - scene) > span:
            continue
        out.append((k, v))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--min', type=float, default=0.5)
    a = ap.parse_args()
    ja, heard, tables = load()
    bad = 0
    for name, rows in tables.items():
        for r in rows:
            cue = r['cue']
            h = heard.get(cue, '')
            keys = (r['keys'] or '').split()
            if not keys:
                continue
            text = ''.join(ja.get(k, '') for k in keys)
            s = sim(h, text)
            if s >= a.min:
                continue
            if is_scream(h) and is_scream(text):
                continue
            m = KEYRE.match(cue)
            best = []
            if m:
                cands = candidates(ja, m.group(5), m.group(1), int(m.group(2)))
                best = sorted(((sim(h, v), k) for k, v in cands), reverse=True)[:2]
            # a merged row whose audio covers only the first line
            first = sim(h, ja.get(keys[0], '')) if len(keys) > 1 else 0
            bad += 1
            print('%s  %-10s %5ss  sim=%.2f  keys=%s' % (name[7], cue, r['sec'], s, ' '.join(keys)))
            print('      слышно : %s' % h[:70])
            print('      текст  : %s' % text.replace('\n', ' / ')[:70])
            if len(keys) > 1 and first >= a.min:
                print('      => похоже, только первая строка %s (sim=%.2f)' % (keys[0], first))
            for bs, bk in best:
                if bs >= a.min and bk not in keys:
                    print('      => лучше подходит %s (sim=%.2f): %s' % (bk, bs, ja[bk].replace('\n', ' / ')[:60]))
    print('\nрасхождений: %d' % bad)


if __name__ == '__main__':
    raise SystemExit(main())
