"""Make a font's atlas taller, so cramped fonts get room for Cyrillic.

YuukiexTechnoSmall fits 22 of the 66 letters and Tiny only 11: their sheets are
simply full. Glyph coordinates are absolute, though, and every font already
ships a different atlas size, so the engine must read the dimensions from the
DDS rather than assume them. Growing the sheet downwards therefore leaves every
existing glyph exactly where it was and adds empty space below.

The atlases are uncompressed ARGB4444 with a full mipmap chain, which is
straightforward to rebuild at a new size.
"""
import argparse
import json
import struct
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from patch_font_cyrillic_probe import encode_dxt5_block


def dds_format(head):
    """Six of the shipped atlases are DXT5, the rest ARGB4444. Writing the
    wrong one produces a file whose header and body disagree."""
    return 'dxt5' if head[84:88] == b'DXT5' else 'argb4444'


def mip_chain(w, h):
    out = []
    while True:
        out.append((w, h))
        if w == 1 and h == 1:
            break
        w = max(1, w // 2)
        h = max(1, h // 2)
    return out


def encode(im):
    """ARGB4444, little-endian, row major."""
    px = im.load()
    w, h = im.size
    buf = bytearray(w * h * 2)
    i = 0
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            v = ((a >> 4) << 12) | ((r >> 4) << 8) | ((g >> 4) << 4) | (b >> 4)
            buf[i] = v & 0xFF
            buf[i + 1] = v >> 8
            i += 2
    return bytes(buf)


def encode_dxt5(im):
    w, h = im.size
    px = im.load()
    out = bytearray()
    for by in range(0, h, 4):
        for bx in range(0, w, 4):
            block = []
            for y in range(by, by + 4):
                for x in range(bx, bx + 4):
                    block.append(px[min(x, w - 1), min(y, h - 1)])
            out += encode_dxt5_block(block)
    return bytes(out)


def build_dds(im, template):
    """Reuse the shipped header so nothing but the size changes -- and encode in
    whatever format that header declares."""
    head = bytearray(template[:128])
    fmt = dds_format(head)
    w, h = im.size
    chain = mip_chain(w, h)
    struct.pack_into('<I', head, 12, h)           # dwHeight
    struct.pack_into('<I', head, 16, w)           # dwWidth
    struct.pack_into('<I', head, 28, len(chain))  # dwMipMapCount
    struct.pack_into('<I', head, 20,
                     ((w + 3) // 4) * ((h + 3) // 4) * 16 if fmt == 'dxt5'
                     else w * 2)                  # dwPitchOrLinearSize
    # Growing downwards appends whole block rows, so each level of the original
    # is a byte-exact prefix of the new one -- as long as the width matches and
    # the height merely doubled. Copying those bytes keeps the shipped glyphs
    # pixel-identical; re-encoding them would add a second generation of DXT5
    # loss for nothing. Zero-filled padding decodes as fully transparent in both
    # formats.
    src = dict(zip(mip_dims_of(template), level_bytes(template)))
    data = bytearray()
    for mw, mh in chain:
        need = (((mw + 3) // 4) * ((mh + 3) // 4) * 16 if fmt == 'dxt5'
                else mw * mh * 2)
        prev = src.get((mw, mh // 2)) if mh % 2 == 0 else None
        if prev is not None and len(prev) <= need:
            data += prev + b'\0' * (need - len(prev))
        else:
            level = im if (mw, mh) == (w, h) else im.resize((mw, mh), Image.LANCZOS)
            data += encode_dxt5(level) if fmt == 'dxt5' else encode(level)
    return bytes(head) + bytes(data)


def mip_dims_of(dds):
    h, w = struct.unpack_from('<2I', dds, 12)
    n = struct.unpack_from('<I', dds, 28)[0] or 1
    out, cw, ch = [], w, h
    for _ in range(n):
        out.append((cw, ch))
        cw, ch = max(1, cw // 2), max(1, ch // 2)
    return out


def level_bytes(dds):
    fmt = dds_format(dds)
    out, off = [], 128
    for cw, ch in mip_dims_of(dds):
        size = (((cw + 3) // 4) * ((ch + 3) // 4) * 16 if fmt == 'dxt5'
                else cw * ch * 2)
        out.append(dds[off:off + size])
        off += size
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--font', required=True)
    ap.add_argument('--dds', required=True, help='shipped .dds')
    ap.add_argument('--atlas', required=True, help='its .png, for the new sheet')
    ap.add_argument('--table', required=True, help='fonts/atlases/<font>.json')
    ap.add_argument('--height', type=int, required=True, help='new height in px')
    ap.add_argument('--out-dir', required=True)
    a = ap.parse_args()

    src = Image.open(a.atlas).convert('RGBA')
    W, H = src.size
    if a.height <= H:
        raise SystemExit('новая высота %d не больше текущей %d' % (a.height, H))
    if a.height % 2:
        raise SystemExit('высота должна быть чётной')

    big = Image.new('RGBA', (W, a.height), (0, 0, 0, 0))
    big.paste(src, (0, 0))

    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    template = Path(a.dds).read_bytes()
    dds_out = out / Path(a.dds).name
    dds_out.write_bytes(build_dds(big, template))
    png_out = out / (a.font + '.png')
    big.save(png_out)

    tbl = json.loads(Path(a.table).read_text(encoding='utf-8'))
    tbl['atlas_size'] = [W, a.height]
    (out / (a.font + '.json')).write_text(
        json.dumps(tbl, ensure_ascii=False, indent=2), encoding='utf-8')

    print('%s: %dx%d -> %dx%d, формат %s'
          % (a.font, W, H, W, a.height, dds_format(template)))
    print('   мипмапов %d, файл %d байт (было %d)'
          % (len(mip_chain(W, a.height)), dds_out.stat().st_size, len(template)))
    print('   записаны %s, %s и таблица' % (dds_out.name, png_out.name))


if __name__ == '__main__':
    raise SystemExit(main())
