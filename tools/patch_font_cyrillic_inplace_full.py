"""Map existing SnowFox glyph slots to the Russian alphabet."""
import argparse
import json
import statistics
import struct
import sys
from dataclasses import replace
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from patch_font_cyrillic_additive import patch_dds_regions
from patch_font_cyrillic_full import RUSSIAN_ALPHABET, WIDE_CHARS
from patch_font_cyrillic_probe import find_font, infer_scale
from sff_dump import Glyph, parse_properties, parse_sff


DEFAULT_FONTS = [
    ("Humnst777BT.sff", "Humnst777BT.dds"),
    ("J4ButtonMedium.sff", "J4ButtonMedium@3x.dds"),
    ("J4ButtonMediumCn.sff", "J4ButtonMediumCn@3x.dds"),
    ("J4ButtonSmall.sff", "J4ButtonSmall@3x.dds"),
    ("J4DialogMessage_Latin.sff", "J4DialogMessage_Latin@3x.dds"),
    ("J4FormCaption.sff", "J4FormCaption@3x.dds"),
    ("J4Message_Latin.sff", "J4Message_Latin@3x.dds"),
    ("J4Message_Latin_Cn.sff", "J4Message_Latin_Cn@3x.dds"),
    ("J4ReportFixed.sff", "J4ReportFixed@3x.dds"),
    ("J4ScreenCaption.sff", "J4ScreenCaption@3x.dds"),
    ("J4ShopPrice.sff", "J4ShopPrice@3x.dds"),
    ("LettrGoth12BT.sff", "LettrGoth12BT.dds"),
    ("YuukiexTechnoExtraLarge.sff", "YuukiexTechnoExtraLarge@3x.dds"),
    ("YuukiexTechnoLarge.sff", "YuukiexTechnoLarge@3x.dds"),
    ("YuukiexTechnoSmall.sff", "YuukiexTechnoSmall@3x.dds"),
    ("YuukiexTechnoSpecialLarge.sff", "YuukiexTechnoSpecialLarge.dds"),
    ("YuukiexTechnoTiny.sff", "YuukiexTechnoTiny@3x.dds"),
]


def template_for(char, by_code):
    if char in WIDE_CHARS:
        candidates = "wmMWH" if char.islower() else "WMHwm"
    elif char.islower():
        candidates = "nomace"
    else:
        candidates = "HNOACE"
    for candidate in candidates:
        if ord(candidate) in by_code:
            return by_code[ord(candidate)]
    raise ValueError('font has no usable template')


def choose_donors(glyphs, chars, use_lower_ascii):
    by_code = {glyph.code: glyph for glyph in glyphs}
    candidates = []
    if use_lower_ascii:
        candidates.extend(by_code[code] for code in range(ord('a'), ord('z') + 1)
                          if code in by_code)
    candidates.extend(
        glyph for glyph in glyphs
        if glyph.code > 0x7e and glyph.w > 0 and glyph.h > 0
        and (use_lower_ascii or chr(glyph.code).isalpha())
        and not (0x0400 <= glyph.code <= 0x052f)
    )

    planned = []
    targets = [(char, template_for(char, by_code)) for char in chars]
    remaining = list(dict.fromkeys(candidates))
    if use_lower_ascii:
        # Compact fonts need only uppercase Cyrillic. Keep balanced cells: a
        # very tall but six-pixel-wide accent is no better than a very wide,
        # five-pixel-high dash.
        typical_width = statistics.median(template.w for _, template in targets)
        typical_height = statistics.median(template.h for _, template in targets)
        remaining = sorted(
            remaining,
            key=lambda glyph: (
                min(glyph.w / typical_width, glyph.h / typical_height),
                min(glyph.w, typical_width) * min(glyph.h, typical_height),
                glyph.w * glyph.h,
            ),
            reverse=True,
        )[:len(chars) + 8]
    # Allocate the hardest (largest) glyphs first so Ж/Ш/Щ never inherit a
    # tiny accent slot just because it happens to be numerically close.
    targets.sort(
        key=lambda item: (
            item[0].isupper(),
            item[0] in WIDE_CHARS,
            item[1].w * item[1].h,
            item[1].w,
        ),
        reverse=True,
    )
    for char, template in targets:
        donor = min(
            remaining,
            key=lambda glyph: (
                max(0, template.h - glyph.h) / template.h,
                max(template.h / glyph.h, template.w / glyph.w),
                abs(glyph.w - template.w) + abs(glyph.h - template.h),
                -glyph.w * glyph.h,
                glyph.code,
            ),
        )
        remaining.remove(donor)
        width = min(template.w, donor.w)
        height = min(template.h, donor.h)
        horizontal_scale = width / max(1, template.w)
        advance = max(width, round(template.advance * horizontal_scale))
        top = template.top + max(0, template.h - height)
        target = replace(
            template,
            code=ord(char),
            x=donor.x,
            y=donor.y,
            w=width,
            h=height,
            top=top,
            advance=advance,
        )
        planned.append((char, donor, target))
    order = {char: index for index, char in enumerate(chars)}
    return sorted(planned, key=lambda item: order[item[0]])


def draw_slots(image, slots, scale, font_path):
    output = image.convert('RGBA')
    draw = ImageDraw.Draw(output)
    rects = []
    heights = {
        True: [target.h * scale for char, _, target in slots if char.isupper()],
        False: [target.h * scale for char, _, target in slots if char.islower()],
    }
    sizes = {
        case: max(5, round(statistics.median(values) * 1.15))
        for case, values in heights.items() if values
    }
    fonts = {
        case: ImageFont.truetype(str(font_path), size)
        for case, size in sizes.items()
    }

    for char, donor, target in slots:
        donor_x, donor_y = donor.x * scale, donor.y * scale
        donor_width, donor_height = donor.w * scale, donor.h * scale
        x, y = target.x * scale, target.y * scale
        width, height = target.w * scale, target.h * scale
        rects.append((donor_x, donor_y, donor_width, donor_height))
        draw.rectangle(
            (donor_x, donor_y, donor_x + donor_width - 1, donor_y + donor_height - 1),
                       fill=(255, 255, 255, 0))
        font = fonts[char.isupper()]
        bbox = draw.textbbox((0, 0), char, font=font)
        rendered = Image.new("RGBA", (max(1, bbox[2] - bbox[0]), max(1, bbox[3] - bbox[1])))
        rendered_draw = ImageDraw.Draw(rendered)
        rendered_draw.text((-bbox[0], -bbox[1]), char, font=font, fill=(255, 255, 255, 255))
        max_width = max(1, width - 2)
        max_height = max(1, height - 2)
        resize_scale = min(1.0, max_width / rendered.width, max_height / rendered.height)
        if resize_scale < 1.0:
            rendered = rendered.resize(
                (max(1, round(rendered.width * resize_scale)),
                 max(1, round(rendered.height * resize_scale))),
                Image.Resampling.LANCZOS,
            )
        tx = round(x + (width - rendered.width) / 2)
        ty = round(y + (height - rendered.height) / 2)
        output.alpha_composite(rendered, (tx, ty))
    return output, rects


def patch_sff_records(path, slots, output):
    replacements = {donor.code: target for _, donor, target in slots}
    data = path.read_bytes()
    patched = bytearray(data)
    pos = 12
    while pos + 8 <= len(data):
        tag = data[pos:pos + 4]
        size = struct.unpack_from('<I', data, pos + 4)[0]
        if tag == b'glpt':
            chunk_start = pos + 8
            chunk = data[chunk_start:chunk_start + size]
            _, data_pos = parse_properties(chunk)
            records = []
            for offset in range(data_pos, len(chunk), 16):
                glyph = Glyph(*struct.unpack_from('<HHHHHHHH', chunk, offset))
                records.append(replacements.get(glyph.code, glyph))
            records.sort(key=lambda glyph: glyph.code)
            record_bytes = b''.join(
                struct.pack('<HHHHHHHH', glyph.code, glyph.x, glyph.y,
                            glyph.w, glyph.h, glyph.left, glyph.top,
                            glyph.advance)
                for glyph in records
            )
            patched[chunk_start + data_pos:chunk_start + size] = record_bytes
            break
        pos += 8 + size
    output.write_bytes(patched)


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(
        description='Put Russian glyphs into existing SnowFox font slots.')
    parser.add_argument('--source-dir', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--font', type=Path, default=None)
    parser.add_argument('--preview', action='store_true')
    args = parser.parse_args()

    font_path = args.font or find_font()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    for sff_name, dds_name in DEFAULT_FONTS:
        sff_path = args.source_dir / sff_name
        dds_path = args.source_dir / dds_name
        _, glyphs = parse_sff(sff_path)
        non_ascii = [glyph for glyph in glyphs
                     if glyph.code > 0x7e and glyph.w > 0 and glyph.h > 0]
        if len(non_ascii) >= len(RUSSIAN_ALPHABET):
            chars = RUSSIAN_ALPHABET
            use_lower_ascii = False
        elif len(non_ascii) + 26 >= 33:
            chars = RUSSIAN_ALPHABET[:33]
            use_lower_ascii = True
        else:
            print('%s: skipped, not enough donor slots' % sff_name)
            continue
        image = Image.open(dds_path).convert('RGBA')
        scale = infer_scale(glyphs, image)
        slots = choose_donors(glyphs, chars, use_lower_ascii)
        patched_image, rects = draw_slots(image, slots, scale, font_path)

        sff_output = args.output_dir / sff_name
        dds_output = args.output_dir / dds_name
        patch_sff_records(sff_path, slots, sff_output)
        dds_output.write_bytes(
            patch_dds_regions(dds_path.read_bytes(), patched_image, rects))
        if args.preview:
            preview = Image.new('RGBA', patched_image.size, (24, 28, 34, 255))
            preview = Image.alpha_composite(preview, patched_image)
            preview.thumbnail((900, 1200), Image.Resampling.LANCZOS)
            preview.convert('RGB').save(args.output_dir / (dds_path.stem + '_preview.png'))

        manifest.append({
            'sff': sff_name,
            'dds': dds_name,
            'scale': scale,
            'glyphs': [
                {'char': char, 'code': ord(char), 'donor': donor.code,
                 'donor_rect': [donor.x * scale, donor.y * scale,
                                donor.w * scale, donor.h * scale],
                 'metrics': [target.x, target.y, target.w, target.h,
                             target.left, target.top, target.advance]}
                for char, donor, target in slots
            ],
        })
        print('%s + %s: remapped %d slots' %
              (sff_name, dds_name, len(slots)))

    (args.output_dir / 'manifest.json').write_text(
        json.dumps({'font': str(font_path), 'fonts': manifest},
                   ensure_ascii=False, indent=2), encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
