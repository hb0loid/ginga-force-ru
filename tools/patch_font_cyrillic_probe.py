from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from dataclasses import replace
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from sff_dump import Glyph, parse_properties, parse_sff


# Enough for a first on-screen proof: "МЕНЮ" and "СЮЖЕТ".
CYRILLIC_SLOTS = [
    ("Е", 0x0415, [0x00C8, 0x00C9, 0x00CA]),
    ("Ж", 0x0416, [0x1E9E, 0x0152, 0x2030, 0x00DF, 0x0153]),
    ("М", 0x041C, [0x00D6, 0x00DC, 0x0152]),
    ("Н", 0x041D, [0x00DC, 0x00CA, 0x00C8]),
    ("С", 0x0421, [0x00C7, 0x00D6]),
    ("Т", 0x0422, [0x00C9, 0x00C8]),
    ("Ю", 0x042E, [0x00CA, 0x25CB, 0x2030, 0x0153]),
]


# SFF index -> DDS index, inferred from atlas dimensions and glyph coordinates.
DEFAULT_PAIRS = [
    (3, 2),
    (4, 5),
    (6, 7),
    (8, 9),
    (12, 13),
    (22, 23),
    (26, 27),
    (28, 29),
    (36, 37),
    (38, 39),
    (40, 41),
    (47, 46),
    (48, 49),
    (50, 51),
    (52, 53),
    (55, 54),
    (56, 57),
]


def find_font() -> Path:
    candidates = [
        Path(r"C:\Windows\Fonts\arialbd.ttf"),
        Path(r"C:\Windows\Fonts\segoeuib.ttf"),
        Path(r"C:\Windows\Fonts\seguisb.ttf"),
        Path(r"C:\Windows\Fonts\arial.ttf"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise SystemExit("no usable Windows TrueType font found")


def mip_dims(width: int, height: int, mip_count: int) -> list[tuple[int, int]]:
    dims = []
    for _ in range(mip_count):
        dims.append((width, height))
        width = max(1, width // 2)
        height = max(1, height // 2)
    return dims


def dds_info(data: bytes) -> dict[str, object]:
    if not data.startswith(b"DDS ") or struct.unpack_from("<I", data, 4)[0] != 124:
        raise ValueError("not a classic DDS file")
    height = struct.unpack_from("<I", data, 12)[0]
    width = struct.unpack_from("<I", data, 16)[0]
    mip_count = struct.unpack_from("<I", data, 28)[0] or 1
    pf_flags = struct.unpack_from("<I", data, 80)[0]
    fourcc = data[84:88]
    rgb_bits = struct.unpack_from("<I", data, 88)[0]
    masks = struct.unpack_from("<IIII", data, 92)
    if fourcc == b"DXT5":
        fmt = "dxt5"
    elif pf_flags & 0x40 and rgb_bits == 16 and masks == (0x0F00, 0x00F0, 0x000F, 0xF000):
        fmt = "argb4444"
    else:
        raise ValueError(
            f"unsupported DDS pixel format: flags={pf_flags:#x} fourcc={fourcc!r} "
            f"bits={rgb_bits} masks={masks!r}"
        )
    return {"width": width, "height": height, "mip_count": mip_count, "format": fmt}


def encode_argb4444_level(image: Image.Image) -> bytes:
    rgba = image.convert("RGBA")
    out = bytearray()
    for r, g, b, a in rgba.getdata():
        rv = (r + 8) // 17
        gv = (g + 8) // 17
        bv = (b + 8) // 17
        av = (a + 8) // 17
        out.extend(((av << 12) | (rv << 8) | (gv << 4) | bv).to_bytes(2, "little"))
    return bytes(out)


def rgb_to_565(r: int, g: int, b: int) -> int:
    """Pack a colour into RGB565.

    Green gets SIX bits, not five. Scaling it to 31 made white encode as 0xFBFF,
    which unpacks to (255, 125, 255): every glyph written into a DXT5 atlas came
    out magenta. It stayed hidden until a DXT5 font finally had Cyrillic on
    screen, because the shipped blocks were never re-encoded.
    """
    return (((r * 31 + 127) // 255) << 11) | (((g * 63 + 127) // 255) << 5) | (
        (b * 31 + 127) // 255
    )


def encode_dxt5_block(pixels: list[tuple[int, int, int, int]]) -> bytes:
    alphas = [p[3] for p in pixels]
    a0 = max(alphas)
    a1 = min(alphas)
    if a0 == a1:
        palette = [a0] * 8
    else:
        palette = [
            a0,
            a1,
            (6 * a0 + a1 + 3) // 7,
            (5 * a0 + 2 * a1 + 3) // 7,
            (4 * a0 + 3 * a1 + 3) // 7,
            (3 * a0 + 4 * a1 + 3) // 7,
            (2 * a0 + 5 * a1 + 3) // 7,
            (a0 + 6 * a1 + 3) // 7,
        ]

    alpha_bits = 0
    for i, alpha in enumerate(alphas):
        index = min(range(8), key=lambda j: abs(palette[j] - alpha))
        alpha_bits |= index << (3 * i)

    color0 = rgb_to_565(255, 255, 255)
    color1 = rgb_to_565(0, 0, 0)
    color_bits = 0
    for i, (_, _, _, alpha) in enumerate(pixels):
        color_index = 0 if alpha else 1
        color_bits |= color_index << (2 * i)

    return (
        bytes([a0, a1])
        + alpha_bits.to_bytes(6, "little")
        + struct.pack("<HHI", color0, color1, color_bits)
    )


def encode_dxt5_level(image: Image.Image) -> bytes:
    rgba = image.convert("RGBA")
    width, height = rgba.size
    pixels = rgba.load()
    out = bytearray()
    for by in range(0, height, 4):
        for bx in range(0, width, 4):
            block = []
            for y in range(4):
                py = min(by + y, height - 1)
                for x in range(4):
                    px = min(bx + x, width - 1)
                    block.append(pixels[px, py])
            out.extend(encode_dxt5_block(block))
    return bytes(out)


def encode_dds_like(original: bytes, image: Image.Image) -> bytes:
    info = dds_info(original)
    width = int(info["width"])
    height = int(info["height"])
    mip_count = int(info["mip_count"])
    fmt = str(info["format"])
    header = original[:128]
    out = bytearray(header)
    base = image.convert("RGBA").resize((width, height), Image.Resampling.LANCZOS)
    for level, (w, h) in enumerate(mip_dims(width, height, mip_count)):
        level_image = base if level == 0 else base.resize((w, h), Image.Resampling.LANCZOS)
        if fmt == "dxt5":
            out.extend(encode_dxt5_level(level_image))
        elif fmt == "argb4444":
            out.extend(encode_argb4444_level(level_image))
        else:
            raise AssertionError(fmt)
    if len(out) != len(original):
        raise ValueError(f"encoded DDS size changed: {len(out)} != {len(original)}")
    return bytes(out)


def patch_sff_codes(path: Path, code_map: dict[int, int], output: Path) -> None:
    data = path.read_bytes()
    pos = 12
    patched = bytearray(data)
    while pos + 8 <= len(data):
        tag = data[pos : pos + 4]
        size = struct.unpack_from("<I", data, pos + 4)[0]
        if tag == b"glpt":
            chunk_start = pos + 8
            chunk = data[chunk_start : chunk_start + size]
            _, data_pos = parse_properties(chunk)
            records = []
            for offset in range(data_pos, len(chunk), 16):
                glyph = Glyph(*struct.unpack_from("<HHHHHHHH", chunk, offset))
                records.append(replace(glyph, code=code_map.get(glyph.code, glyph.code)))
            records.sort(key=lambda glyph: glyph.code)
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
                for glyph in records
            )
            patched[chunk_start + data_pos : chunk_start + size] = record_bytes
            break
        pos += 8 + size
    output.write_bytes(patched)


def infer_scale(glyphs: list[Glyph], image: Image.Image) -> int:
    max_x = max((glyph.x + glyph.w for glyph in glyphs), default=1)
    max_y = max((glyph.y + glyph.h for glyph in glyphs), default=1)
    sx = image.width / max_x
    sy = image.height / max_y
    if sx >= 2.5 and sy >= 2.5:
        return 3
    return 1


def pick_slots(glyphs: list[Glyph]) -> dict[int, tuple[str, Glyph]]:
    glyph_by_code = {glyph.code: glyph for glyph in glyphs}
    used: set[int] = set()
    picked: dict[int, tuple[str, Glyph]] = {}
    for char, target_code, candidates in CYRILLIC_SLOTS:
        for candidate in candidates:
            if candidate in glyph_by_code and candidate not in used:
                picked[target_code] = (char, glyph_by_code[candidate])
                used.add(candidate)
                break
        else:
            raise ValueError(f"no replacement slot for U+{target_code:04X} {char}")
    return picked


def draw_probe_glyphs(image: Image.Image, slots: dict[int, tuple[str, Glyph]], scale: int, font_path: Path) -> Image.Image:
    patched = image.convert("RGBA")
    draw = ImageDraw.Draw(patched)
    for _, (char, glyph) in slots.items():
        x = glyph.x * scale
        y = glyph.y * scale
        w = max(1, glyph.w * scale)
        h = max(1, glyph.h * scale)
        draw.rectangle((x, y, x + w - 1, y + h - 1), fill=(255, 255, 255, 0))

        pad = max(1, int(min(w, h) * 0.05))
        font_size = max(6, int(h * 1.15))
        while font_size > 4:
            font = ImageFont.truetype(str(font_path), font_size)
            bbox = draw.textbbox((0, 0), char, font=font)
            bw = bbox[2] - bbox[0]
            bh = bbox[3] - bbox[1]
            if bw <= w - pad * 2 and bh <= h - pad * 2:
                break
            font_size -= 1

        tx = x + (w - bw) / 2 - bbox[0]
        ty = y + (h - bh) / 2 - bbox[1]
        draw.text((tx, ty), char, font=font, fill=(255, 255, 255, 255))
    return patched


def parse_pair(value: str) -> tuple[int, int]:
    if ":" not in value:
        raise argparse.ArgumentTypeError("pair must be SFF_INDEX:DDS_INDEX")
    left, right = value.split(":", 1)
    return int(left, 10), int(right, 10)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Patch selected Ginga Force font atlases with Cyrillic probe glyphs.")
    parser.add_argument("--source-dir", type=Path, default=Path("extracted/common_font_work"))
    parser.add_argument("--output-dir", type=Path, default=Path("build/font_cyrillic_probe"))
    parser.add_argument("--pair", action="append", type=parse_pair, help="Patch SFF_INDEX:DDS_INDEX. Defaults to UI candidates.")
    parser.add_argument("--font", type=Path, default=None)
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()

    font_path = args.font or find_font()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    pairs = args.pair or DEFAULT_PAIRS
    replacements: list[dict[str, object]] = []

    for sff_index, dds_index in pairs:
        sff_path = args.source_dir / f"{sff_index:04d}_snowfox-font.sff"
        dds_path = args.source_dir / f"{dds_index:04d}_dds.dds"
        if not sff_path.exists() or not dds_path.exists():
            print(f"skip {sff_index:04d}:{dds_index:04d}: missing files")
            continue

        _, glyphs = parse_sff(sff_path)
        try:
            slots = pick_slots(glyphs)
        except ValueError as exc:
            print(f"skip {sff_index:04d}:{dds_index:04d}: {exc}")
            continue

        image = Image.open(dds_path).convert("RGBA")
        scale = infer_scale(glyphs, image)
        patched_image = draw_probe_glyphs(image, slots, scale, font_path)
        patched_dds = encode_dds_like(dds_path.read_bytes(), patched_image)

        dds_out = args.output_dir / f"{dds_index:04d}_dds_cyrillic_probe.dds"
        sff_out = args.output_dir / f"{sff_index:04d}_snowfox-font_cyrillic_probe.sff"
        dds_out.write_bytes(patched_dds)

        code_map = {slot.code: target_code for target_code, (_, slot) in slots.items()}
        patch_sff_codes(sff_path, code_map, sff_out)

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
                "letters": "".join(char for char, _, _ in CYRILLIC_SLOTS),
            }
        )
        print(f"patched SFF {sff_index:04d} + DDS {dds_index:04d} scale={scale}")

    (args.output_dir / "manifest.json").write_text(
        json.dumps({"font": str(font_path), "replacements": replacements}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"wrote {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
