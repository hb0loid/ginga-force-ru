"""Experimental additive SFF writer.

The files parse correctly, but Ginga Force ignores glyph records appended past
the original table. Keep this tool as evidence; use
patch_font_cyrillic_inplace_full.py for working game patches.
"""
import argparse
import json
import math
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from patch_font_cyrillic_additive import patch_sff_additive
from patch_font_cyrillic_probe import (
    dds_info,
    encode_argb4444_level,
    encode_dxt5_level,
    find_font,
    infer_scale,
    mip_dims,
)
from sff_dump import Glyph, parse_sff


RUSSIAN_ALPHABET = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдеёжзийклмнопрстуфхцчшщъыьэюя"
DEFAULT_PAIRS = [
    ("LettrGoth12BT.sff", "LettrGoth12BT.dds"),
    ("YuukiexTechnoExtraLarge.sff", "YuukiexTechnoExtraLarge@3x.dds"),
]
WIDE_CHARS = set("ДЖМФЦШЩЪЫЮджмфцшщъыю")


@dataclass(frozen=True)
class PlannedGlyph:
    char: str
    glyph: Glyph


def template_for(char, by_code):
    if char in WIDE_CHARS:
        candidates = "wmMWH" if char.islower() else "WMHwm"
    elif char.islower():
        candidates = "nomace"
    else:
        candidates = "HNOACE"
    for candidate in candidates:
        glyph = by_code.get(ord(candidate))
        if glyph is not None:
            return glyph
    raise ValueError('font has no usable Latin template glyph')


def plan_glyphs(glyphs, logical_width, logical_height):
    by_code = {glyph.code: glyph for glyph in glyphs}
    existing = set(by_code)
    x = 0
    y = max((glyph.y + glyph.h for glyph in glyphs), default=0) + 4
    row_height = 0
    planned = []

    for char in RUSSIAN_ALPHABET:
        code = ord(char)
        if code in existing:
            continue
        template = template_for(char, by_code)
        width = template.w
        if char in WIDE_CHARS:
            wide = by_code.get(ord('W')) or by_code.get(ord('M')) or template
            width = max(width, wide.w)
        width = max(1, width)
        height = max(1, template.h)
        advance = max(template.advance, width)

        if x + width + 2 > logical_width:
            x = 0
            y += row_height + 3
            row_height = 0
        glyph = Glyph(code, x, y, width, height,
                      template.left, template.top, advance)
        planned.append(PlannedGlyph(char, glyph))
        x += width + 2
        row_height = max(row_height, height)

    required_height = y + row_height + 4
    output_height = max(logical_height, int(math.ceil(required_height / 16.0) * 16))
    return planned, output_height


def draw_glyphs(original, planned, scale, logical_height, font_path):
    output = Image.new('RGBA',
                       (original.width, logical_height * scale),
                       (255, 255, 255, 0))
    output.paste(original.convert('RGBA'), (0, 0))
    draw = ImageDraw.Draw(output)
    font_cache = {}

    for item in planned:
        glyph = item.glyph
        x, y = glyph.x * scale, glyph.y * scale
        width, height = glyph.w * scale, glyph.h * scale
        draw.rectangle((x, y, x + width - 1, y + height - 1),
                       fill=(255, 255, 255, 0))

        font_size = max(5, int(height * 1.15))
        while font_size > 4:
            font = font_cache.setdefault(
                font_size, ImageFont.truetype(str(font_path), font_size))
            bbox = draw.textbbox((0, 0), item.char, font=font)
            if bbox[2] - bbox[0] <= max(1, width - 2) and \
                    bbox[3] - bbox[1] <= max(1, height - 2):
                break
            font_size -= 1
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]
        tx = x + (width - text_width) / 2 - bbox[0]
        ty = y + (height - text_height) / 2 - bbox[1]
        draw.text((tx, ty), item.char, font=font, fill=(255, 255, 255, 255))
    return output


def encode_resized_dds(original, image):
    info = dds_info(original)
    width, height = image.size
    fmt = str(info['format'])
    mip_count = int(math.floor(math.log2(max(width, height)))) + 1
    header = bytearray(original[:128])
    struct.pack_into('<I', header, 12, height)
    struct.pack_into('<I', header, 16, width)
    if fmt == 'dxt5':
        top_size = ((width + 3) // 4) * ((height + 3) // 4) * 16
    else:
        top_size = width * 2
    struct.pack_into('<I', header, 20, top_size)
    struct.pack_into('<I', header, 28, mip_count)

    out = bytearray(header)
    base = image.convert('RGBA')
    for level, (level_width, level_height) in enumerate(
            mip_dims(width, height, mip_count)):
        level_image = base if level == 0 else base.resize(
            (level_width, level_height), Image.Resampling.LANCZOS)
        if fmt == 'dxt5':
            out += encode_dxt5_level(level_image)
        elif fmt == 'argb4444':
            out += encode_argb4444_level(level_image)
        else:
            raise AssertionError(fmt)
    return bytes(out)


def parse_pair(value):
    if ':' not in value:
        raise argparse.ArgumentTypeError('pair must be SFF_NAME:DDS_NAME')
    return tuple(value.split(':', 1))


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(
        description='Add full Russian Cyrillic glyphs to SnowFox fonts.')
    parser.add_argument('--source-dir', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--pair', action='append', type=parse_pair)
    parser.add_argument('--font', type=Path, default=None)
    parser.add_argument('--preview', action='store_true')
    args = parser.parse_args()

    font_path = args.font or find_font()
    pairs = args.pair or DEFAULT_PAIRS
    args.output_dir.mkdir(parents=True, exist_ok=True)
    manifest = []

    for sff_name, dds_name in pairs:
        sff_path = args.source_dir / sff_name
        dds_path = args.source_dir / dds_name
        props, glyphs = parse_sff(sff_path)
        original_image = Image.open(dds_path).convert('RGBA')
        scale = infer_scale(glyphs, original_image)
        logical_width = original_image.width // scale
        logical_height = original_image.height // scale
        planned, output_height = plan_glyphs(
            glyphs, logical_width, logical_height)
        patched_image = draw_glyphs(
            original_image, planned, scale, output_height, font_path)

        sff_output = args.output_dir / sff_name
        dds_output = args.output_dir / dds_name
        patch_sff_additive(sff_path, [item.glyph for item in planned], sff_output)
        dds_output.write_bytes(encode_resized_dds(dds_path.read_bytes(), patched_image))
        if args.preview:
            preview = Image.new('RGBA', patched_image.size, (24, 28, 34, 255))
            preview = Image.alpha_composite(preview, patched_image)
            preview.thumbnail((900, 1200), Image.Resampling.LANCZOS)
            preview.convert('RGB').save(args.output_dir / (dds_path.stem + '_preview.png'))

        manifest.append({
            'sff': sff_name,
            'dds': dds_name,
            'source_count': props.get('Count'),
            'added_count': len(planned),
            'scale': scale,
            'source_size': list(original_image.size),
            'output_size': list(patched_image.size),
        })
        print('%s + %s: added=%d, DDS %dx%d -> %dx%d' % (
            sff_name, dds_name, len(planned),
            original_image.width, original_image.height,
            patched_image.width, patched_image.height))

    (args.output_dir / 'manifest.json').write_text(
        json.dumps({'font': str(font_path), 'fonts': manifest},
                   ensure_ascii=False, indent=2), encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
