from __future__ import annotations

import argparse
import json
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from patch_font_cyrillic_probe import (
    DEFAULT_PAIRS,
    CYRILLIC_SLOTS,
    dds_info,
    encode_dxt5_block,
    find_font,
    infer_scale,
    mip_dims,
)
from sff_dump import Glyph, parse_properties, parse_sff


TEMPLATE_CODES = {
    "Е": ord("E"),
    "Ж": ord("W"),
    "М": ord("M"),
    "Н": ord("H"),
    "С": ord("C"),
    "Т": ord("T"),
    "Ю": ord("W"),
}


@dataclass(frozen=True)
class DrawnGlyph:
    code: int
    char: str
    glyph: Glyph
    rect: tuple[int, int, int, int]


def argb4444_pixel(pixel: tuple[int, int, int, int]) -> bytes:
    r, g, b, a = pixel
    rv = (r + 8) // 17
    gv = (g + 8) // 17
    bv = (b + 8) // 17
    av = (a + 8) // 17
    return ((av << 12) | (rv << 8) | (gv << 4) | bv).to_bytes(2, "little")


def dds_level_offsets(info: dict[str, object]) -> list[tuple[int, int, int, int]]:
    width = int(info["width"])
    height = int(info["height"])
    fmt = str(info["format"])
    offset = 128
    levels: list[tuple[int, int, int, int]] = []
    for w, h in mip_dims(width, height, int(info["mip_count"])):
        levels.append((offset, w, h, 16 if fmt == "dxt5" else 2))
        if fmt == "dxt5":
            offset += ((w + 3) // 4) * ((h + 3) // 4) * 16
        elif fmt == "argb4444":
            offset += w * h * 2
        else:
            raise AssertionError(fmt)
    return levels


def patch_dds_regions(original: bytes, patched_image: Image.Image, rects: list[tuple[int, int, int, int]]) -> bytes:
    info = dds_info(original)
    fmt = str(info["format"])
    base_w = int(info["width"])
    base_h = int(info["height"])
    out = bytearray(original)
    base = patched_image.convert("RGBA").resize((base_w, base_h), Image.Resampling.LANCZOS)

    for level, (offset, w, h, _) in enumerate(dds_level_offsets(info)):
        level_image = base if level == 0 else base.resize((w, h), Image.Resampling.LANCZOS)
        pixels = level_image.load()
        for rx, ry, rw, rh in rects:
            x0 = max(0, int(rx * w / base_w) - 2)
            y0 = max(0, int(ry * h / base_h) - 2)
            x1 = min(w, int((rx + rw) * w / base_w) + 3)
            y1 = min(h, int((ry + rh) * h / base_h) + 3)
            if x0 >= x1 or y0 >= y1:
                continue

            if fmt == "argb4444":
                for y in range(y0, y1):
                    row = offset + (y * w + x0) * 2
                    for x in range(x0, x1):
                        out[row : row + 2] = argb4444_pixel(pixels[x, y])
                        row += 2
            elif fmt == "dxt5":
                blocks_w = (w + 3) // 4
                for by in range(y0 // 4, (y1 + 3) // 4):
                    for bx in range(x0 // 4, (x1 + 3) // 4):
                        block_pixels = []
                        for yy in range(4):
                            py = min(by * 4 + yy, h - 1)
                            for xx in range(4):
                                px = min(bx * 4 + xx, w - 1)
                                block_pixels.append(pixels[px, py])
                        block_offset = offset + (by * blocks_w + bx) * 16
                        out[block_offset : block_offset + 16] = encode_dxt5_block(block_pixels)
            else:
                raise AssertionError(fmt)

    return bytes(out)


def measure_text(draw: ImageDraw.ImageDraw, font_path: Path, char: str, w: int, h: int) -> tuple[ImageFont.FreeTypeFont, tuple[int, int, int, int]]:
    font_size = max(6, int(h * 1.18))
    while font_size > 4:
        font = ImageFont.truetype(str(font_path), font_size)
        bbox = draw.textbbox((0, 0), char, font=font)
        if bbox[2] - bbox[0] <= max(1, w - 2) and bbox[3] - bbox[1] <= max(1, h - 2):
            return font, bbox
        font_size -= 1
    font = ImageFont.truetype(str(font_path), font_size)
    return font, draw.textbbox((0, 0), char, font=font)


def build_new_glyphs(glyphs: list[Glyph], image: Image.Image, scale: int, font_path: Path) -> tuple[Image.Image, list[DrawnGlyph]]:
    by_code = {glyph.code: glyph for glyph in glyphs}
    existing_codes = set(by_code)
    logical_w = image.width // scale
    logical_h = image.height // scale
    max_y = max((glyph.y + glyph.h for glyph in glyphs), default=0)
    y = max_y + 6
    x = 0
    row_h = 0
    patched = image.convert("RGBA")
    draw = ImageDraw.Draw(patched)
    drawn: list[DrawnGlyph] = []

    for char, code, _ in CYRILLIC_SLOTS:
        if code in existing_codes:
            continue
        template = by_code.get(TEMPLATE_CODES[char]) or by_code.get(ord("M"))
        if template is None:
            raise ValueError(f"no ASCII template for {char}")

        w = max(1, template.w)
        h = max(1, template.h)
        advance = max(template.advance, w)
        if char in {"Ж", "Ю"}:
            wide = by_code.get(ord("W")) or by_code.get(ord("M")) or template
            w = max(w, wide.w)
            h = max(h, wide.h)
            advance = max(advance, wide.advance)

        if x + w + 2 > logical_w:
            x = 0
            y += row_h + 4
            row_h = 0
        if y + h + 2 > logical_h:
            raise ValueError(f"not enough free atlas space for {char}")

        glyph = Glyph(code, x, y, w, h, template.left, template.top, advance)
        px, py, pw, ph = x * scale, y * scale, w * scale, h * scale
        draw.rectangle((px, py, px + pw - 1, py + ph - 1), fill=(255, 255, 255, 0))
        font, bbox = measure_text(draw, font_path, char, pw, ph)
        tx = px + (pw - (bbox[2] - bbox[0])) / 2 - bbox[0]
        ty = py + (ph - (bbox[3] - bbox[1])) / 2 - bbox[1]
        draw.text((tx, ty), char, font=font, fill=(255, 255, 255, 255))
        drawn.append(DrawnGlyph(code, char, glyph, (px, py, pw, ph)))

        x += w + 4
        row_h = max(row_h, h)

    return patched, drawn


def patch_sff_additive(path: Path, added: list[Glyph], output: Path) -> None:
    data = path.read_bytes()
    pos = 12
    chunks: list[tuple[bytes, bytes]] = []
    while pos + 8 <= len(data):
        tag = data[pos : pos + 4]
        size = struct.unpack_from("<I", data, pos + 4)[0]
        chunks.append((tag, data[pos + 8 : pos + 8 + size]))
        pos += 8 + size

    rebuilt = bytearray(b"RIFF\x00\x00\x00\x00SFFT")
    for tag, chunk in chunks:
        if tag == b"glpt":
            props, data_pos = parse_properties(chunk)
            glyph_data = chunk[data_pos:]
            glyphs = [
                Glyph(*struct.unpack_from("<HHHHHHHH", glyph_data, offset))
                for offset in range(0, len(glyph_data), 16)
            ]
            by_code = {glyph.code: glyph for glyph in glyphs}
            for glyph in added:
                by_code[glyph.code] = glyph
            glyphs = sorted(by_code.values(), key=lambda glyph: glyph.code)

            prop_payload = bytearray(chunk[:data_pos])
            count_pos = find_count_value_offset(prop_payload)
            if count_pos is not None:
                struct.pack_into("<I", prop_payload, count_pos, len(glyphs))
            record_bytes = b"".join(
                struct.pack(
                    "<HHHHHHHH",
                    glyph.code,
                    glyph.x,
                    glyph.y,
                    glyph.w,
                    glyph.h,
                    glyph.left,
                    glyph.top,
                    glyph.advance,
                )
                for glyph in glyphs
            )
            chunk = bytes(prop_payload) + record_bytes

        rebuilt.extend(tag)
        rebuilt.extend(len(chunk).to_bytes(4, "little"))
        rebuilt.extend(chunk)

    struct.pack_into("<I", rebuilt, 4, len(rebuilt) - 8)
    output.write_bytes(rebuilt)


def find_count_value_offset(payload: bytearray) -> int | None:
    pos = 0
    while pos + 4 <= len(payload):
        name_len = struct.unpack_from("<I", payload, pos)[0]
        name = payload[pos + 4 : pos + 4 + name_len].rstrip(b"\x00").decode("ascii")
        pos += 4 + name_len
        if name == "Data":
            return None
        if pos + 4 > len(payload):
            return None
        if name == "Count":
            return pos
        pos += 4
    return None


def parse_pair(value: str) -> tuple[int, int]:
    if ":" not in value:
        raise argparse.ArgumentTypeError("pair must be SFF_INDEX:DDS_INDEX")
    left, right = value.split(":", 1)
    return int(left, 10), int(right, 10)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Add Cyrillic probe glyphs without hijacking existing glyph slots.")
    parser.add_argument("--source-dir", type=Path, default=Path("extracted/common_font_work"))
    parser.add_argument("--output-dir", type=Path, default=Path("build/font_cyrillic_additive"))
    parser.add_argument("--pair", action="append", type=parse_pair)
    parser.add_argument("--font", type=Path, default=None)
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()

    font_path = args.font or find_font()
    pairs = args.pair or DEFAULT_PAIRS
    args.output_dir.mkdir(parents=True, exist_ok=True)
    replacements: list[dict[str, object]] = []

    for sff_index, dds_index in pairs:
        sff_path = args.source_dir / f"{sff_index:04d}_snowfox-font.sff"
        dds_path = args.source_dir / f"{dds_index:04d}_dds.dds"
        if not sff_path.exists() or not dds_path.exists():
            continue
        _, glyphs = parse_sff(sff_path)
        image = Image.open(dds_path).convert("RGBA")
        scale = infer_scale(glyphs, image)
        try:
            patched_image, drawn = build_new_glyphs(glyphs, image, scale, font_path)
        except ValueError as exc:
            print(f"skip {sff_index:04d}:{dds_index:04d}: {exc}")
            continue
        if not drawn:
            continue

        dds_out = args.output_dir / f"{dds_index:04d}_dds_cyrillic_additive.dds"
        sff_out = args.output_dir / f"{sff_index:04d}_snowfox-font_cyrillic_additive.sff"
        dds_out.write_bytes(patch_dds_regions(dds_path.read_bytes(), patched_image, [item.rect for item in drawn]))
        patch_sff_additive(sff_path, [item.glyph for item in drawn], sff_out)

        if args.preview:
            preview = Image.new("RGBA", patched_image.size, (24, 28, 34, 255))
            preview = Image.alpha_composite(preview, patched_image)
            preview.thumbnail((700, 700), Image.Resampling.LANCZOS)
            preview.convert("RGB").save(args.output_dir / f"{dds_index:04d}_preview.png")

        replacements.append(
            {
                "sff_index": sff_index,
                "dds_index": dds_index,
                "scale": scale,
                "dds": str(dds_out),
                "sff": str(sff_out),
                "glyphs": [{"char": item.char, "code": item.code, "rect": item.rect} for item in drawn],
            }
        )
        print(f"patched SFF {sff_index:04d} + DDS {dds_index:04d} scale={scale} added={len(drawn)}")

    (args.output_dir / "manifest.json").write_text(
        json.dumps({"font": str(font_path), "replacements": replacements}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"wrote {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
