from __future__ import annotations

import argparse
import json
import struct
import sys
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class Glyph:
    code: int
    x: int
    y: int
    w: int
    h: int
    left: int
    top: int
    advance: int


def parse_properties(payload: bytes) -> tuple[dict[str, int], int]:
    props: dict[str, int] = {}
    pos = 0
    while pos < len(payload):
        name_len = struct.unpack_from("<I", payload, pos)[0]
        name = payload[pos + 4 : pos + 4 + name_len].rstrip(b"\x00").decode("ascii")
        pos += 4 + name_len
        if name == "Data":
            return props, pos
        value = struct.unpack_from("<I", payload, pos)[0]
        pos += 4
        props[name] = value
    return props, pos


def parse_sff(path: Path) -> tuple[dict[str, int], list[Glyph]]:
    data = path.read_bytes()
    if not data.startswith(b"RIFF") or data[8:12] != b"SFFT":
        raise ValueError(f"not a SnowFox SFFT font: {path}")

    pos = 12
    chunks: dict[bytes, bytes] = {}
    while pos + 8 <= len(data):
        tag = data[pos : pos + 4]
        size = struct.unpack_from("<I", data, pos + 4)[0]
        chunks[tag] = data[pos + 8 : pos + 8 + size]
        pos += 8 + size

    if b"glpt" not in chunks:
        raise ValueError(f"SFFT has no glpt chunk: {path}")

    props, data_pos = parse_properties(chunks[b"glpt"])
    glyph_data = chunks[b"glpt"][data_pos:]
    if len(glyph_data) % 16 != 0:
        raise ValueError(f"unexpected glyph data size: {len(glyph_data)}")

    glyphs = [
        Glyph(*struct.unpack_from("<HHHHHHHH", glyph_data, offset))
        for offset in range(0, len(glyph_data), 16)
    ]
    return props, glyphs


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Dump SnowFox SFFT glyph records.")
    parser.add_argument("fonts", nargs="+", type=Path)
    parser.add_argument("--jsonl", action="store_true")
    args = parser.parse_args()

    fonts: list[Path] = []
    for font in args.fonts:
        if any(char in str(font) for char in "*?[]"):
            fonts.extend(sorted(Path().glob(str(font))))
        else:
            fonts.append(font)

    for font in fonts:
        props, glyphs = parse_sff(font)
        codes = [glyph.code for glyph in glyphs]
        payload = {
            "font": str(font),
            "props": props,
            "entries": len(glyphs),
            "min_code": min(codes) if codes else None,
            "max_code": max(codes) if codes else None,
            "has_cyrillic": any(0x0400 <= code <= 0x052F for code in codes),
        }
        if args.jsonl:
            for glyph in glyphs:
                print(json.dumps({"font": str(font), **asdict(glyph)}, ensure_ascii=False))
        else:
            print(json.dumps(payload, ensure_ascii=False))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
