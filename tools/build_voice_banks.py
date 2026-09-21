"""Build every wave bank that has Russian recordings waiting for it.

`build_xwb.py` does one bank; this finds which banks the files in voices_ru
belong to and drives it for each, always from a pristine copy of the bank
rather than from whatever is installed. Rebuilding from an already-patched
bank would still work, but then nothing would ever check itself: the verify
step compares the result against the untouched original.

The pristine copies live in build/factory_banks. A bank is seeded there once,
and only if it has no PCM entry where one of our cues sits -- a PCM entry there
means Russian audio is already inside, so that file is not a valid original.

    python tools/build_voice_banks.py --dir voices_ru --out build/voices_ready
"""
import argparse
import csv
import os
import shutil
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import xwb

GAME = Path(r'C:\Program Files (x86)\Steam\steamapps\common\GingaForce')
WAV = GAME / 'wav' / 'Win'
FACTORY = ROOT / 'build/factory_banks'
# Банк главы A уже переписан в игре; его нетронутая копия -- вот эта.
KNOWN_ORIGINALS = {'WaveBank_StageA': WAV / 'WaveBank_StageA.xwb.bak-20260830-000317'}


def cue_map(csv_path):
    out = {}
    for r in csv.DictReader(open(csv_path, encoding='utf-8')):
        out[r['cue']] = (r['wavebank'], int(r['track']))
    return out


def seed_factory(bank, tracks):
    """Положить нетронутую копию банка в кэш, если её ещё нет."""
    dst = FACTORY / (bank + '.xwb')
    if dst.exists():
        return dst, None
    src = KNOWN_ORIGINALS.get(bank, WAV / (bank + '.xwb'))
    if not src.exists():
        return None, 'нет исходного банка %s' % src
    b = xwb.parse(str(src))
    dirty = [i for i in tracks
             if i < b['count'] and b['entries'][i].tag == 0]
    if dirty:
        return None, ('в %s уже стоит несжатый звук на местах %s — это не оригинал, '
                      'нужна резервная копия до первой установки'
                      % (src.name, ' '.join(map(str, dirty[:6]))))
    FACTORY.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return dst, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', default=str(ROOT / 'voices_ru'))
    ap.add_argument('--out', default=str(ROOT / 'build/voices_ready'))
    ap.add_argument('--csv', default=str(ROOT / 'extracted/voices/voices.csv'))
    a = ap.parse_args()

    cues = cue_map(a.csv)
    files = sorted(Path(a.dir).glob('*.wav'))
    if not files:
        print('в %s нет записей' % a.dir)
        return 0

    banks = {}
    unknown = []
    for f in files:
        info = cues.get(f.stem)
        if info is None:
            unknown.append(f.stem)
            continue
        banks.setdefault(info[0], []).append(info[1])

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    built, failed = [], []
    for bank, tracks in sorted(banks.items()):
        src, err = seed_factory(bank, tracks)
        if err:
            failed.append('%s: %s' % (bank, err))
            continue
        r = subprocess.run([sys.executable, str(TOOLS / 'build_xwb.py'),
                            '--bank', str(src), '--dir', a.dir,
                            '--out', str(out / (bank + '.xwb')), '--csv', a.csv],
                           capture_output=True, text=True, encoding='utf-8')
        head = next((l for l in (r.stdout or '').splitlines()
                     if l.startswith('банк')), '')
        check = next((l for l in (r.stdout or '').splitlines()
                      if 'сверка' in l), '')
        if r.returncode or 'РАСХОЖДЕНИЕ' in check:
            failed.append('%s: %s' % (bank, (check or r.stderr or '').strip()[:160]))
            continue
        built.append(bank)
        print('%s' % head)
        print('   %s' % check.strip())

    if unknown:
        print()
        print('не понял, куда положить (нет такой реплики в voices.csv): %s'
              % ' '.join(unknown[:8]))
    print()
    print('собрано банков: %d' % len(built))
    if failed:
        print('НЕ СОБРАЛИСЬ:')
        for f in failed:
            print('  ' + f)
    print('в %s' % out)
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
