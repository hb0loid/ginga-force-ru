"""Transcribe voice clips that have no subtitle in the scenario.

The scenario text only covers dialogue; the game also plays voice cues that
are triggered from code (shop, results screen, in-flight callouts). For those
there is nothing to align against, so we let Whisper hear them and write what
it heard next to a guess about where the cue is used -- the guess comes from
which strings sit next to the cue name inside the game executable.

    py -3.11 tools/transcribe_orphans.py            # all 115 clips
    py -3.11 tools/transcribe_orphans.py --model small --cpu   # quick check

Output: review/orphans.tsv (cue, char, sec, where, ja_heard, ja_alt, note).
"""
import argparse
import glob
import io
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import tsvfile

VOICES = ROOT / 'extracted/voices'
OUT = ROOT / 'review/orphans.tsv'

# Откуда игра дёргает наборы Z9x: рядом с именем кью в exe лежат строки того же
# экрана. Подтверждено просмотром GingaForce_x64_Release.exe (не патчим, только
# читаем).
WHERE = {
    'Z95': 'магазин (рядом с ShopMainButton / ShopListForm_*)',
    'Z96': 'итоги главы (рядом с ChapterRank*Icon)',
    'Z98': 'во время полёта (рядом с GameResult_Hint_* и stagenorm.csv)',
    'Z90': 'таблица 13 персонажей, набор 1 (первые три рядом с настройками экрана)',
    'Z91': 'таблица 13 персонажей, набор 2',
    'Z92': 'таблица 13 персонажей, набор 3',
    'Z93': 'таблица 13 персонажей, набор 4',
    'Z94': 'таблица 13 персонажей, набор 5',
    'Z97': 'в exe не упоминается — возможно, не используется',
    'Z80': 'в exe не упоминается',
    'Z03': 'сюжетная сцена Z03, реплики в сценарии нет',
    'Z06': 'сюжетная сцена Z06, реплики в сценарии нет',
}


def orphans():
    rows = []
    for p in sorted(glob.glob(str(ROOT / 'review/voices_*.tsv'))):
        for r in tsvfile.read(p):
            if not (r.get('keys') or '').strip():
                rows.append(r)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', default='large-v3')
    ap.add_argument('--cpu', action='store_true')
    ap.add_argument('--only', help='подстрока кью, например Z98')
    a = ap.parse_args()

    from faster_whisper import WhisperModel
    if a.cpu:
        model = WhisperModel(a.model, device='cpu', compute_type='int8')
    else:
        model = WhisperModel(a.model, device='cuda', compute_type='float16')

    rows = orphans()
    if a.only:
        rows = [r for r in rows if a.only in r['cue']]
    out = []
    for r in rows:
        wav = VOICES / r['wav']
        cue = r['cue']
        # Две попытки: с подсказкой о жанре и без. Короткие выкрики Whisper
        # любит додумывать, второй вариант помогает отличить слышимое от
        # выдуманного.
        heard = []
        for prompt in ('シューティングゲームのボイス。', None):
            segs, info = model.transcribe(
                str(wav), language='ja', beam_size=5, best_of=5,
                temperature=0.0, initial_prompt=prompt,
                condition_on_previous_text=False,
                vad_filter=False, without_timestamps=True)
            heard.append(''.join(s.text for s in segs).strip())
        stage = cue[:3]
        where = WHERE.get(stage, '')
        if stage in ('A01', 'A06', 'B04', 'C07'):
            where = 'глава %s, сцена %s — в сценарии реплики нет' % (cue[0], stage)
        out.append({
            'cue': cue, 'char': r['char'], 'sec': r['sec'], 'where': where,
            'ja_heard': heard[0], 'ja_alt': heard[1] if heard[1] != heard[0] else '',
            'ru': '', 'note': '',
        })
        print('%-10s %5ss  %s' % (cue, r['sec'], heard[0]), flush=True)

    OUT.parent.mkdir(exist_ok=True)
    tsvfile.write(OUT, ['cue', 'char', 'sec', 'where', 'ja_heard', 'ja_alt', 'ru', 'note'], out)
    print('->', OUT, len(out))


if __name__ == '__main__':
    raise SystemExit(main())
