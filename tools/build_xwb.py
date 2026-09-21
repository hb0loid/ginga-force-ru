"""Rebuild an XACT wave bank, replacing chosen waves with your own.

The bank is a header, a 96-byte bank record, one 24-byte record per wave and
then the wave data back to back. Nothing here is compressed or checksummed, so
a wave can simply be swapped for one of a different length as long as every
following offset is recomputed.

The replacements go in as 16-bit PCM rather than the ADPCM the voices ship as.
That is not a shortcut: entry 0 of WaveBank_StageA is already PCM, so the bank
format and the game's mixer both take it, and encoding to XACT's ADPCM variant
would risk the audio for no gain but size.

The wave bank carries no names -- the cue name lives in the sound bank -- so
which record to replace comes from the track number in voices.csv, written when
the voices were extracted.

    python tools/build_xwb.py --bank <WaveBank_StageA.xwb> --dir voices_ru \\
        --out build/voice/WaveBank_StageA.xwb
"""
import argparse
import csv
import os
import struct
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xwb

ROOT = Path(__file__).resolve().parent.parent
HEADER = 52                      # 'WBND', version, header version, 5 regions


def read_wav(path):
    """Return (pcm_bytes, rate, channels, bits).

    Sizes in the header are not trusted: a file written to a pipe carries
    0xFFFFFFFF for both RIFF and data, and several of the generated voices do.
    """
    d = path.read_bytes()
    if d[:4] != b'RIFF' or d[8:12] != b'WAVE':
        raise SystemExit('%s: не WAV' % path.name)
    pos, fmt, data = 12, None, None
    while pos + 8 <= len(d):
        tag = d[pos:pos + 4]
        size = struct.unpack_from('<I', d, pos + 4)[0]
        body = pos + 8
        if tag == b'fmt ':
            fmt = struct.unpack_from('<HHIIHH', d, body)
        elif tag == b'data':
            end = len(d) if size in (0xFFFFFFFF, 0) or body + size > len(d) else body + size
            data = d[body:end]
            break
        if size in (0xFFFFFFFF, 0):
            break
        pos = body + size + (size & 1)
    if not fmt or data is None:
        raise SystemExit('%s: не нашёл fmt/data' % path.name)
    tag, ch, rate, _, _, bits = fmt
    if tag != 1 or bits != 16:
        raise SystemExit('%s: нужен несжатый PCM 16 бит, а тут формат %d/%d бит'
                         % (path.name, tag, bits))
    return data[:len(data) // (2 * ch) * (2 * ch)], rate, ch, bits


def pcm_format(rate, channels):
    """The packed format dword, exactly as the bank's own PCM entry encodes it."""
    return (0                      # tag 0 = PCM
            | (channels << 2)
            | (rate << 5)
            | ((channels * 2) << 23)   # block align in bytes
            | (1 << 31))               # 16 bit


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bank', required=True)
    ap.add_argument('--dir', required=True, help='папка с готовой озвучкой')
    ap.add_argument('--csv', default=str(ROOT / 'extracted/voices/voices.csv'))
    ap.add_argument('--out', required=True)
    a = ap.parse_args()

    bank = Path(a.bank)
    b = xwb.parse(str(bank))
    d = b['data']
    align = b['align'] or 4
    name = b['name']

    # cue -> record number, for the waves this bank holds
    track = {r['cue']: int(r['track']) for r in
             csv.DictReader(open(a.csv, encoding='utf-8'))
             if r['wavebank'] == name}

    new = {}
    for f in sorted(Path(a.dir).glob('*.wav')):
        cue = f.stem
        if cue not in track:
            continue
        pcm, rate, ch, _ = read_wav(f)
        i = track[cue]
        if i >= b['count']:
            raise SystemExit('%s: запись %d, а в банке их %d' % (cue, i, b['count']))
        new[i] = (cue, pcm, rate, ch, f)
    if not new:
        print('в %s нет ни одного файла для банка %s' % (a.dir, name))
        return 1

    meta_off = struct.unpack_from('<II', d, 12 + 8)[0]
    data_off = struct.unpack_from('<II', d, 12 + 8 * 4)[0]

    meta = bytearray()
    blob = bytearray()
    for e in b['entries']:
        if e.index in new:
            cue, pcm, rate, ch, src = new[e.index]
            payload = pcm
            fd = ((len(pcm) // (2 * ch)) << 4)      # duration in samples, flags 0
            mfmt = pcm_format(rate, ch)
            loop = (0, 0)
        else:
            payload = d[e.off:e.off + e.len]
            o = meta_off + e.index * b['meta_elem']
            fd, mfmt = struct.unpack_from('<II', d, o)
            loop = struct.unpack_from('<II', d, o + 16)
        meta += struct.pack('<IIIIII', fd, mfmt, len(blob), len(payload), *loop)
        blob += payload
        while len(blob) % align:
            blob += b'\0'

    out = bytearray(d[:data_off])
    out[meta_off:meta_off + len(meta)] = meta
    struct.pack_into('<II', out, 12 + 8 * 4, data_off, len(blob))
    out += blob

    dst = Path(a.out)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(bytes(out))

    print('банк %s: записей %d, заменено %d' % (name, b['count'], len(new)))
    print('  %d -> %d байт' % (len(d), len(out)))
    for i in sorted(new):
        cue, pcm, rate, ch, src = new[i]
        old = b['entries'][i]
        print('  #%3d %-14s %5.2f с -> %5.2f с  (%d Гц, %s)'
              % (i, cue, old.dur / old.rate if old.rate else 0,
                 len(pcm) / (2.0 * ch * rate), rate, src.name))

    # read the result back and compare, because a wrong offset makes noise, not
    # an error, and noise is only heard once it is already in the game
    chk = xwb.parse(str(dst))
    bad = []
    for e in chk['entries']:
        raw = chk['data'][e.off:e.off + e.len]
        if e.index in new:
            if raw != new[e.index][1]:
                bad.append('#%d %s' % (e.index, new[e.index][0]))
        else:
            o = b['entries'][e.index]
            if raw != d[o.off:o.off + o.len]:
                bad.append('#%d (не трогали)' % e.index)
    print('  сверка: %s' % ('все %d записей читаются как надо' % chk['count']
                            if not bad else 'РАСХОЖДЕНИЕ ' + ', '.join(bad[:5])))
    print('записано %s' % dst)
    return 1 if bad else 0


if __name__ == '__main__':
    raise SystemExit(main())
