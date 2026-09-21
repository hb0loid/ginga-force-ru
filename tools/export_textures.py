"""Inventory of every picture the game ships, as editable PNG plus a manifest.

Walks all .sfa archives (common.sfa from the factory backup, so nothing we
built leaks into the reference set), decodes every DDS/PNG entry to a PNG in
textures/original/<archive>/<entry>.png and records what it was -- format,
size, mip count -- in review/textures.tsv. The PNG is the top mip only; the
builder regenerates the chain when the picture goes back.

review/textures.tsv is the owner's worksheet: the `text` and `note` columns
are theirs and survive a re-run (rows are merged by key).

    py -3.11 tools/export_textures.py             # everything (~2300 pictures)
    py -3.11 tools/export_textures.py --only stage_a
"""
import argparse
import glob
import io
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import tsvfile
from sfa2 import open_archive
from sfa2_extract import entry_bytes

GAME = Path(r'C:\Program Files (x86)\Steam\steamapps\common\GingaForce')
FACTORY_COMMON = GAME / 'common.sfa.bak-20260607-171740'
OUT = ROOT / 'textures/original'
TABLE = ROOT / 'review/textures.tsv'
HEAD = ['key', 'archive', 'entry', 'format', 'w', 'h', 'mips', 'text', 'note']
IMAGE_EXT = ('.dds', '.png')


def dds_info(d):
    """(format label, w, h, mips) from a DDS header."""
    h = d[:128]
    height, width = struct.unpack_from('<II', h, 12)
    mips = struct.unpack_from('<I', h, 28)[0] or 1
    fourcc = h[84:88]
    if fourcc.strip(b'\0'):
        return fourcc.decode('ascii'), width, height, mips
    bits, rm, gm, bm, am = struct.unpack_from('<5I', h, 88)
    return 'RGB%d(%08x,%08x,%08x,%08x)' % (bits, rm, gm, bm, am), width, height, mips


def decode_masked(d, width, height):
    """Uncompressed DDS by bitmask -- Pillow does not take every layout."""
    bits, rm, gm, bm, am = struct.unpack_from('<5I', d, 88)
    bpp = bits // 8
    px = np.frombuffer(d, dtype={1: np.uint8, 2: np.uint16, 4: np.uint32}[bpp],
                       count=width * height, offset=128).astype(np.uint32)

    def chan(mask, absent):
        if not mask:
            return np.full(px.shape, absent, np.uint8)
        shift = (mask & -mask).bit_length() - 1
        n = bin(mask).count('1')
        v = (px & mask) >> shift
        return ((v * 255) // ((1 << n) - 1)).astype(np.uint8)

    rgba = np.stack([chan(rm, 0), chan(gm, 0), chan(bm, 0), chan(am, 255)], axis=-1)
    return Image.fromarray(rgba.reshape(height, width, 4))


def png_name(key):
    """PNG-текстуры остаются под своим именем, DDS получают суффикс .png."""
    return key if key.lower().endswith('.png') else key + '.png'


def decode(name, d):
    if name.lower().endswith('.png'):
        return Image.open(io.BytesIO(d)).convert('RGBA')
    fmt, w, h, _ = dds_info(d)
    if fmt.startswith('RGB'):
        return decode_masked(d, w, h)
    return Image.open(io.BytesIO(d)).convert('RGBA')


def archives(only):
    for p in sorted(GAME.glob('*.sfa')):
        if only and only.lower() not in p.name.lower():
            continue
        src = FACTORY_COMMON if p.name == 'common.sfa' else p
        yield p.stem, src


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', help='часть имени архива, например stage_a')
    a = ap.parse_args()

    old = {}
    if TABLE.exists():
        old = {r['key']: r for r in tsvfile.read(TABLE)}
    rows = dict(old) if a.only else {}
    failed = []
    for stem, src in archives(a.only):
        ar = open_archive(str(src))
        n = 0
        for e in ar['entries']:
            if not e.name.lower().endswith(IMAGE_EXT):
                continue
            key = stem + '/' + e.name.replace('\\', '/')
            d = entry_bytes(ar, e)
            try:
                im = decode(e.name, d)
            except Exception as ex:
                failed.append('%s: %s' % (key, ex))
                continue
            if e.name.lower().endswith('.dds'):
                fmt, w, h, mips = dds_info(d)
            else:
                fmt, w, h, mips = 'PNG', im.width, im.height, 1
            dst = OUT / png_name(key)
            dst.parent.mkdir(parents=True, exist_ok=True)
            im.save(dst)
            prev = old.get(key, {})
            rows[key] = {'key': key, 'archive': stem, 'entry': e.name,
                         'format': fmt, 'w': str(w), 'h': str(h), 'mips': str(mips),
                         'text': prev.get('text', ''), 'note': prev.get('note', '')}
            n += 1
        print('%-20s %4d картинок' % (stem, n), flush=True)

    TABLE.parent.mkdir(exist_ok=True)
    tsvfile.write(TABLE, HEAD, [rows[k] for k in sorted(rows)])
    print('-> %s: %d строк' % (TABLE, len(rows)))
    if failed:
        print('НЕ РАЗОБРАЛ %d:' % len(failed))
        for f in failed[:20]:
            print('  ' + f)
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
