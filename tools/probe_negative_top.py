"""Is `top` signed? Move one glyph above the line box and look.

The whole ceiling on ink above the baseline rests on `top` being unsigned, so
0 is as high as a glyph can start. But the shipped J4FormCaption stores
top=65535 for Å, which is either -1 or a glyph thrown 196000 px off screen, and
the neighbouring `left` field is definitely signed. If the engine reads `top`
signed too, every tight font gets as much headroom as it needs.

Writes only the `top` of the chosen characters; nothing else moves.
"""
import argparse
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sff_dump import Glyph, parse_properties, parse_sff


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sff', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--chars', required=True)
    ap.add_argument('--top', type=int, required=True,
                    help='new top in units; negative is stored as two-s complement')
    a = ap.parse_args()

    want = {ord(c) for c in a.chars}
    raw = a.top & 0xFFFF
    data = bytearray(Path(a.sff).read_bytes())
    pos, hits = 12, []
    while pos + 8 <= len(data):
        tag = bytes(data[pos:pos + 4])
        size = struct.unpack_from('<I', data, pos + 4)[0]
        if tag == b'glpt':
            start = pos + 8
            chunk = bytes(data[start:start + size])
            _, dpos = parse_properties(chunk)
            for off in range(dpos, len(chunk), 16):
                g = Glyph(*struct.unpack_from('<HHHHHHHH', chunk, off))
                if g.code in want:
                    struct.pack_into('<H', data, start + off + 12, raw)
                    hits.append((chr(g.code), g.top, a.top))
            break
        pos += 8 + size
    if not hits:
        raise SystemExit('ни один из символов не найден')
    Path(a.out).write_bytes(bytes(data))

    _, check = parse_sff(Path(a.out))
    got = {g.code: g.top for g in check}
    for ch, was, now in hits:
        print('   %r  top %d -> %d (в файле %d)' % (ch, was, now, got[ord(ch)]))
    print('записано %s' % a.out)


if __name__ == '__main__':
    raise SystemExit(main())
