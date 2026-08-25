"""Extract Ginga Force voice lines from XACT wave banks into per-character folders.

Cue names look like  A01-02-AL  =  stage A, scene 01, line 02, character AL.
The XWB files carry no names, so the cue -> wave index mapping comes from the
matching SoundBank_*.xsb.

Usage:
    python tools/extract_voices.py "<game>\wav\Win" extracted\voices
"""
import os, re, sys, csv, struct, subprocess, argparse
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xsb, xwb

VOICE_RE = re.compile(r'^(?P<stage>[A-Z])(?P<scene>\d{2})-(?P<line>\d{2}[a-z]?)-(?P<char>[A-Z]{2})$')

# Cue suffix -> folder. Codes are the first two letters of the game's internal
# character names (ALex, MArgaret, CEram, FAng, TIny...). Names confirmed from
# the credits cast list and Cr_*.png portrait assets in J4Credits.sfa.
CHAR_DIRS = {
    'AL': 'AL_Alex',        # Alex        - Daiki Abe
    'MA': 'MA_Margaret',    # Margaret    - Yumi Shimizu
    'NI': 'NI_Nina',        # Nina        - Yuri Kato
    'BR': 'BR_Brown',       # Capt. Brown - Daiki Abe
    'JA': 'JA_Jack',        # Jack        - Daisuke Ishida
    'TI': 'TI_Tiny',        # credited "Tini"  - Shiori Izawa
    'GH': 'GH_Garna',       # Garna       - Mizuki Hagino
    'CE': 'CE_Ceram',       # credited "Seram" - Masatoshi Kii
    'GE': 'GE_Genzo',       # Genzo       - Tomoyuki Terai
    'FA': 'FA_Fang',        # credited "Fuan"  - Kenta Sasa
    'NA': 'NA_Natsuki',     # Natsuki     - Natsue Sasamoto
    'VI': 'VI_Viridian',    # Viridian    - Tomoyuki Terai
    'SP': 'SP_Specia',      # Specia      - Mami Uchida
    'FS': 'FS_Specia_cutscene',   # same character as SP, cutscene cue set
}


def collect(wav_dir):
    """Return list of dicts describing every voice cue found."""
    banks = {}       # xwb basename -> parsed bank
    rows = []
    seen = {}
    for f in sorted(os.listdir(wav_dir)):
        if not f.endswith('.xsb'):
            continue
        sb = xsb.parse(os.path.join(wav_dir, f))
        for cue, refs in sb['cues']:
            m = VOICE_RE.match(cue)
            if not m or len(refs) != 1:
                continue
            wb_idx, track = refs[0]
            wb_name = sb['wbnames'][wb_idx]
            path = os.path.join(wav_dir, wb_name + '.xwb')
            if wb_name not in banks:
                banks[wb_name] = xwb.parse(path)
            bank = banks[wb_name]
            if track >= bank['count']:
                print('  ! %s -> %s#%d out of range' % (cue, wb_name, track))
                continue
            key = (wb_name, track)
            if cue in seen and seen[cue] != key:
                print('  ! duplicate cue name %s in %s' % (cue, f))
            seen[cue] = key
            e = bank['entries'][track]
            rows.append(dict(cue=cue, soundbank=sb['bank'], wavebank=wb_name,
                             track=track, entry=e, bank=bank, **m.groupdict()))
    # de-duplicate cues that appear in more than one soundbank
    uniq, out = set(), []
    for r in rows:
        if r['cue'] in uniq:
            continue
        uniq.add(r['cue'])
        out.append(r)
    return out


def write_one(row, outdir, to_pcm):
    e, bank = row['entry'], row['bank']
    riff, fmt = xwb.to_wav(e, bank['data'])
    row['format'] = fmt
    if riff is None:
        print('  ! %s: unsupported format %s' % (row['cue'], fmt))
        return None
    d = os.path.join(outdir, CHAR_DIRS.get(row['char'], row['char']))
    os.makedirs(d, exist_ok=True)
    dest = os.path.join(d, row['cue'] + '.wav')
    if fmt == 'PCM' or not to_pcm:
        with open(dest, 'wb') as fh:
            fh.write(riff)
    else:
        p = subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y',
                            '-f', 'wav', '-i', 'pipe:0',
                            '-c:a', 'pcm_s16le', dest],
                           input=riff, stdout=subprocess.DEVNULL,
                           stderr=subprocess.PIPE)
        if p.returncode != 0:
            print('  ! ffmpeg failed on %s: %s' % (row['cue'], p.stderr.decode()[:200]))
            return None
    return dest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('wav_dir')
    ap.add_argument('outdir')
    ap.add_argument('--keep-adpcm', action='store_true',
                    help='write the original ADPCM stream instead of decoding to PCM')
    ap.add_argument('--jobs', type=int, default=8)
    a = ap.parse_args()

    rows = collect(a.wav_dir)
    print('found %d voice cues' % len(rows))
    os.makedirs(a.outdir, exist_ok=True)

    with ThreadPoolExecutor(max_workers=a.jobs) as ex:
        paths = list(ex.map(lambda r: write_one(r, a.outdir, not a.keep_adpcm), rows))

    ok = 0
    man = os.path.join(a.outdir, 'voices.csv')
    with open(man, 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['cue', 'char', 'stage', 'scene', 'line', 'soundbank',
                    'wavebank', 'track', 'src_format', 'channels', 'rate',
                    'seconds', 'file'])
        for r, p in zip(rows, paths):
            if p is None:
                continue
            ok += 1
            e = r['entry']
            w.writerow([r['cue'], r['char'], r['stage'], r['scene'], r['line'],
                        r['soundbank'], r['wavebank'], r['track'], r['format'],
                        e.channels, e.rate,
                        '%.3f' % (e.dur / e.rate if e.rate else 0),
                        os.path.relpath(p, a.outdir).replace(chr(92), '/')])
    print('wrote %d/%d files' % (ok, len(rows)))
    print('manifest: %s' % man)


if __name__ == '__main__':
    main()
