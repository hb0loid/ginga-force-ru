"""Let Whisper hear every voice clip once, so the alignment can be checked.

Writes review/heard.tsv (cue, sec, heard). Resumable: cues already in the
file are skipped.

    py -3.11 tools/hear_all.py
"""
import csv
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import tsvfile

OUT = ROOT / 'review/heard.tsv'
VOICES = ROOT / 'extracted/voices'


def main():
    from faster_whisper import WhisperModel
    model = WhisperModel('large-v3', device='cuda', compute_type='float16')
    done = {}
    if OUT.exists():
        done = {r['cue']: r for r in tsvfile.read(OUT)}
    rows = list(done.values())
    todo = [r for r in csv.DictReader(open(VOICES / 'voices.csv', encoding='utf-8'))
            if r['cue'] not in done]
    for i, r in enumerate(todo, 1):
        segs, _ = model.transcribe(str(VOICES / r['file']), language='ja',
                                   beam_size=5, temperature=0.0,
                                   condition_on_previous_text=False,
                                   without_timestamps=True)
        heard = ''.join(s.text for s in segs).strip()
        rows.append({'cue': r['cue'], 'sec': r['seconds'], 'heard': heard})
        if i % 25 == 0 or i == len(todo):
            tsvfile.write(OUT, ['cue', 'sec', 'heard'], rows)
            print('%d/%d' % (i, len(todo)), flush=True)
    print('->', OUT, len(rows))


if __name__ == '__main__':
    raise SystemExit(main())
