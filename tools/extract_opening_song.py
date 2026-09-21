"""Extract the opening song used by the current English intro.

The cue ``Ginga_Force_Re_mix_Op-size`` is simple cue 0 in
SoundBank_Common.xsb and points to StreamBank_Common.xwb track 13.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import xwb


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--game', default=r'C:\Program Files (x86)\Steam\steamapps\common\GingaForce')
    parser.add_argument('--out', default=str(ROOT / 'extracted/opening_song/Ginga_Force_Re_mix_Op-size.wav'))
    args = parser.parse_args()

    bank_path = Path(args.game) / 'wav/Win/StreamBank_Common.xwb'
    bank = xwb.parse(str(bank_path))
    entry = bank['entries'][13]
    riff, fmt = xwb.to_wav(entry, bank['data'])
    if riff is None:
        raise SystemExit('Unsupported opening-song format: %s' % fmt)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(riff)
    print('%s: track 13, %s, %.3f s, %d bytes' %
          (out, fmt, entry.dur / entry.rate, len(riff)))


if __name__ == '__main__':
    main()
