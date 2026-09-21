"""Build a font by APPENDING glyph records instead of stealing existing ones.

The repointing builder is limited by however many records a font can spare, and
the caption faces spare far too few -- J4ScreenCaption has 33 against the 66 of
a full Russian alphabet. But the record count is not fixed by the format: the
glpt chunk carries a "Count" property and its length implies the same number,
so the table can simply grow. Nothing is taken from Latin, and the donor pool
stops mattering.

Falls back to nothing and refuses loudly if a font's structure does not match
what the shipped files use, because a wrong Count silently truncates the table.
"""
import argparse
import base64
import dataclasses
import io
import json
import os
import struct
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patch_font_cyrillic_additive import patch_dds_regions
from sff_dump import Glyph, parse_properties, parse_sff

CYR = range(0x0400, 0x0530)


def load_atlas(project, fallback=None):
    d = project.get('atlas_data')
    if d and ',' in d:
        return Image.open(io.BytesIO(base64.b64decode(d.split(',', 1)[1]))).convert('RGBA')
    if fallback:
        return Image.open(fallback).convert('RGBA')
    raise SystemExit('project has no atlas_data and no --atlas given')


def prop_spans(chunk):
    """Offsets of every property value, plus where the records start."""
    spans, pos = {}, 0
    while pos < len(chunk):
        n = struct.unpack_from('<I', chunk, pos)[0]
        name = chunk[pos + 4:pos + 4 + n].rstrip(b'\x00').decode('ascii')
        pos += 4 + n
        if name == 'Data':
            return spans, pos
        spans[name] = pos
        pos += 4
    raise SystemExit('glpt chunk has no Data marker')


def chunks_of(data):
    if not data.startswith(b'RIFF') or data[8:12] != b'SFFT':
        raise SystemExit('not a SnowFox SFFT font')
    out, pos = [], 12
    while pos + 8 <= len(data):
        tag = data[pos:pos + 4]
        size = struct.unpack_from('<I', data, pos + 4)[0]
        out.append((tag, data[pos + 8:pos + 8 + size]))
        pos += 8 + size
    return out


def sgn(v):
    return v - 65536 if v > 32767 else v


def shipped_tweaks(proj, sff_path, scale):
    """left/top/advance the project changed on glyphs it did not draw.

    Returns the changes to apply and the glyphs whose BOX was moved -- those
    cannot be honoured, because the atlas is only rewritten where Cyrillic was
    drawn, so a moved box would read someone else's pixels.
    """
    shipped = {g.code: g for g in parse_sff(sff_path)[1]}
    tweaks, moved = {}, []
    for g in proj.get('glyphs', []):
        code = g['code']
        if code in CYR or g.get('isNew') or code not in shipped:
            continue
        cur = shipped[code]
        if (g['x'] // scale, g['y'] // scale, g['w'] // scale, g['h'] // scale) \
                != (cur.x, cur.y, cur.w, cur.h):
            moved.append(g['ch'])
            continue
        want = {}
        if sgn(g.get('left', 0)) != sgn(cur.left):
            want['left'] = sgn(g.get('left', 0)) & 0xFFFF
        if sgn(g.get('top', 0)) != sgn(cur.top):
            want['top'] = sgn(g.get('top', 0)) & 0xFFFF
        adv = g.get('adv', g.get('advance'))
        if adv is not None and adv != cur.advance:
            want['advance'] = adv
        if want:
            tweaks[code] = want
    return tweaks, moved


def rebuild(sff_path, new_glyphs, out_path, space_adv=None, tweaks=None):
    data = sff_path.read_bytes()
    chunks = chunks_of(data)
    made = False
    rebuilt = []
    for tag, body in chunks:
        if tag != b'glpt':
            rebuilt.append((tag, body))
            continue
        spans, dpos = prop_spans(body)
        if 'Count' not in spans:
            raise SystemExit('glpt has no Count property; refusing to guess')
        old = [Glyph(*struct.unpack_from('<HHHHHHHH', body, o))
               for o in range(dpos, len(body), 16)]
        by_code = {g.code: g for g in old}
        for g in new_glyphs:
            by_code[g.code] = g                      # replace or add
        # Metric tweaks to shipped glyphs. The editor lets you nudge a
        # guillemet's left bearing the same as any letter, and until now those
        # edits were dropped here: the preview showed the fix, the game kept the
        # old spacing. Only left/top/advance are honoured -- x/y/w/h decide
        # where the pixels are read from, and the atlas is not rewritten for
        # shipped glyphs, so moving the box would show the wrong picture.
        for code, want in (tweaks or {}).items():
            cur = by_code.get(code)
            if cur is None:
                continue
            by_code[code] = dataclasses.replace(cur, **want)
        if space_adv is not None and 0x20 in by_code:
            by_code[0x20] = dataclasses.replace(by_code[0x20], advance=space_adv)
        records = sorted(by_code.values(), key=lambda g: g.code)
        head = bytearray(body[:dpos])
        struct.pack_into('<I', head, spans['Count'], len(records))
        body = bytes(head) + b''.join(
            struct.pack('<HHHHHHHH', g.code, g.x, g.y, g.w, g.h, g.left, g.top, g.advance)
            for g in records)
        rebuilt.append((tag, body))
        made = (len(old), len(records))
    if not made:
        raise SystemExit('no glpt chunk found')

    out = bytearray(b'RIFF' + b'\0\0\0\0' + b'SFFT')
    for tag, body in rebuilt:
        out += tag + struct.pack('<I', len(body)) + body
    struct.pack_into('<I', out, 4, len(out) - 8)
    out_path.write_bytes(bytes(out))
    return made


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', required=True)
    ap.add_argument('--sff', required=True)
    ap.add_argument('--dds', required=True)
    ap.add_argument('--out-dir', required=True)
    ap.add_argument('--atlas', default=None)
    ap.add_argument('--upper-only', action='store_true',
                    help='keep only А-Я Ё, for a table that must not grow')
    a = ap.parse_args()

    proj = json.load(open(a.project, encoding='utf-8'))
    scale = proj['scale']
    base_units = proj['baseline_units']
    if not base_units:
        raise SystemExit('baseline_units is 0 -- every top would be wrong')

    drawn = [g for g in proj['glyphs'] if g['code'] in CYR]
    if a.upper_only:
        drawn = [g for g in drawn if g['code'] < 0x0430 or g['code'] == 0x0401]
    if not drawn:
        raise SystemExit('project contains no Cyrillic glyphs')

    off = [g['ch'] for g in drawn if any(g[k] % scale for k in ('x', 'y', 'w', 'h'))]
    if off:
        raise SystemExit('off the %d px grid: %s' % (scale, ' '.join(off)))

    atlas = load_atlas(proj, a.atlas)
    # left and top are both signed in this format -- 280 shipped glyphs store a
    # negative top, so a letter may legitimately start above the line box.
    new = [Glyph(code=g['code'],
                 x=g['x'] // scale, y=g['y'] // scale,
                 w=g['w'] // scale, h=g['h'] // scale,
                 left=g.get('left', 0) & 0xFFFF,
                 top=g['top'] & 0xFFFF,
                 advance=g.get('adv', g.get('advance', g['w'] // scale)))
           for g in drawn]

    outd = Path(a.out_dir)
    outd.mkdir(parents=True, exist_ok=True)
    sff_out = outd / Path(a.sff).name
    dds_out = outd / Path(a.dds).name
    space_adv = proj.get('space_adv')
    tweaks, moved = shipped_tweaks(proj, Path(a.sff), scale)
    before, after = rebuild(Path(a.sff), new, sff_out, space_adv, tweaks)
    dds_out.write_bytes(patch_dds_regions(
        Path(a.dds).read_bytes(), atlas,
        [(g['x'], g['y'], g['w'], g['h']) for g in drawn]))

    print('atlas %s scale=%dx baseline=%d' % (atlas.size, scale, base_units))
    print('records %d -> %d (added %d, %d letters drawn)'
          % (before, after, after - before, len(new)))
    if space_adv is not None:
        print('пробел: %d единиц' % space_adv)
    if tweaks:
        print('правки метрик у заводских знаков: %d' % len(tweaks))
        for code, want in sorted(tweaks.items()):
            print('   %r %s' % (chr(code),
                                ', '.join('%s=%d' % (k, sgn(v)) for k, v in want.items())))
    if moved:
        print('НЕ ПРИМЕНЕНО (сдвинута рамка, а пиксели атласа не переносятся): %s'
              % ' '.join(moved))
    print('wrote %s' % sff_out)
    print('wrote %s' % dds_out)

    props, check = parse_sff(sff_out)
    got = {g.code: g for g in check}
    neg = sum(1 for n in new if n.top > 32767)
    if neg:
        print('глифов с отрицательным top: %d (формат это допускает)' % neg)
    bad = [g['ch'] for g, n in zip(drawn, new)
           if got.get(n.code) != n]
    print('Count property: %d, records read back: %d' % (props.get('Count'), len(check)))
    print('round-trip: %s' % ('OK, all %d match' % len(new) if not bad
                              else 'MISMATCH on ' + ' '.join(bad)))
    return 1 if bad or props.get('Count') != len(check) else 0


if __name__ == '__main__':
    raise SystemExit(main())
