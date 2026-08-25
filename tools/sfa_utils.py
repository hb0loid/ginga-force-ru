from __future__ import annotations

import hashlib
import json
import re
import zlib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable


MAGIC = b"SnowFoxArcFine"
GZIP_MAGIC = b"\x1f\x8b\x08"


@dataclass(frozen=True)
class SfaStream:
    index: int
    offset: int
    compressed_size: int
    uncompressed_size: int
    sha1: str
    kind: str
    extension: str
    sample: str


def read_sfa_header(data: bytes) -> tuple[int, int, int]:
    if not data.startswith(MAGIC):
        raise ValueError("not a SnowFoxArcFine archive")

    table_size = int.from_bytes(data[len(MAGIC) : len(MAGIC) + 4], "little")
    payload_offset = len(MAGIC) + 4 + table_size
    return len(MAGIC), table_size, payload_offset


def iter_gzip_streams(data: bytes) -> Iterable[tuple[int, int, bytes]]:
    _, _, payload_offset = read_sfa_header(data)
    offset = data.find(GZIP_MAGIC, payload_offset)

    while offset >= 0 and offset < len(data):
        inflater = zlib.decompressobj(16 + zlib.MAX_WBITS)
        uncompressed = inflater.decompress(data[offset:])
        uncompressed += inflater.flush()
        compressed_size = len(data[offset:]) - len(inflater.unused_data)
        if compressed_size <= 0:
            break

        yield offset, compressed_size, uncompressed

        next_offset = offset + compressed_size
        if next_offset >= len(data):
            break
        if data[next_offset : next_offset + len(GZIP_MAGIC)] == GZIP_MAGIC:
            offset = next_offset
        else:
            offset = data.find(GZIP_MAGIC, next_offset)


def gzip_pack(
    data: bytes,
    *,
    level: int = 9,
    extra: bytes | None = None,
    filename: bytes | None = None,
) -> bytes:
    flags = 0
    if extra is not None:
        if len(extra) > 0xFFFF:
            raise ValueError("gzip extra field is limited to 65535 bytes")
        flags |= 0x04
    if filename is not None:
        if b"\x00" in filename:
            raise ValueError("gzip filename field cannot contain NUL bytes")
        flags |= 0x08

    header = bytearray(GZIP_MAGIC)
    header.append(flags)
    header.extend((0).to_bytes(4, "little"))
    header.append(2 if level == 9 else 4 if level == 1 else 0)
    header.append(255)

    if extra is not None:
        header.extend(len(extra).to_bytes(2, "little"))
        header.extend(extra)
    if filename is not None:
        header.extend(filename)
        header.append(0)

    compressor = zlib.compressobj(level, zlib.DEFLATED, -zlib.MAX_WBITS)
    body = compressor.compress(data) + compressor.flush()
    trailer = (zlib.crc32(data) & 0xFFFFFFFF).to_bytes(4, "little")
    trailer += (len(data) & 0xFFFFFFFF).to_bytes(4, "little")
    return bytes(header) + body + trailer


def gzip_pack_exact_size(data: bytes, target_size: int, *, level: int = 9) -> bytes:
    candidates = [gzip_pack(data, level=level)]
    if len(candidates[0]) > target_size:
        candidates.append(gzip_pack_zopfli(data))

    smallest = min(len(candidate) for candidate in candidates)
    for packed in candidates:
        padded = gzip_pad_exact_size(packed, target_size)
        if padded is not None:
            return padded

    raise ValueError(
        f"compressed data is {smallest - target_size} bytes too large "
        f"({smallest} > {target_size})"
    )


def gzip_pad_exact_size(packed: bytes, target_size: int) -> bytes | None:
    delta = target_size - len(packed)
    if delta < 0:
        return None
    if delta == 0:
        return packed
    if not packed.startswith(GZIP_MAGIC) or packed[3] != 0:
        return None

    flags = 0
    extra = b""
    filename = None
    if delta == 1:
        flags = 0x08
        filename = b""
    else:
        flags = 0x04
        extra_len = min(delta - 2, 0xFFFF)
        extra = b"\x00" * extra_len
        remaining = delta - (2 + extra_len)
        if remaining:
            flags |= 0x08
            filename = b"p" * (remaining - 1)

    header = bytearray(packed[:3])
    header.append(flags)
    header.extend(packed[4:10])
    if flags & 0x04:
        header.extend(len(extra).to_bytes(2, "little"))
        header.extend(extra)
    if flags & 0x08:
        header.extend(filename or b"")
        header.append(0)

    padded = bytes(header) + packed[10:-8] + packed[-8:]
    if len(padded) != target_size:
        raise AssertionError(f"internal gzip padding error: {len(padded)} != {target_size}")
    return padded


def gzip_pack_zopfli(data: bytes) -> bytes:
    try:
        import zopfli.gzip
    except ImportError:
        return gzip_pack(data, level=9)
    return zopfli.gzip.compress(data)


def decompress_gzip_member(data: bytes) -> tuple[bytes, int]:
    inflater = zlib.decompressobj(16 + zlib.MAX_WBITS)
    uncompressed = inflater.decompress(data)
    uncompressed += inflater.flush()
    used = len(data) - len(inflater.unused_data)
    return uncompressed, used


def classify(data: bytes) -> tuple[str, str]:
    if data.startswith(b"DDS "):
        return "dds", ".dds"
    if data.startswith(b"LWSC"):
        return "lightwave-scene", ".lws"
    if data.startswith(b"Name="):
        return "font-table-text", ".font.txt"
    if data.startswith(b"<?xml"):
        return "xml", ".xml"
    if data.startswith(b"RIFF"):
        form = data[8:12]
        if form in (b"SFF\x00", b"SFFT"):
            return "snowfox-font", ".sff"
        if form == b"SFPE":
            return "snowfox-particle-emitter", ".sfpe"
        if form == b"SFMC":
            return "snowfox-motion-clip", ".sfmc"
        if form == b"SF3O":
            return "snowfox-3d-object", ".sf3o"
        return "riff", ".riff"
    if looks_like_text(data):
        return "text", ".txt"
    return data[:4].hex(), ".bin"


def looks_like_text(data: bytes) -> bool:
    if not data:
        return False
    sample = data[: min(len(data), 4096)]
    for encoding in ("utf-8", "cp932"):
        try:
            text = sample.decode(encoding)
            printable = sum(ch.isprintable() or ch in "\r\n\t" for ch in text)
            return printable / len(text) > 0.85
        except UnicodeDecodeError:
            pass

    printable = sum(32 <= b < 127 or b in (9, 10, 13) for b in sample)
    return printable / len(sample) > 0.85


def make_sample(data: bytes, limit: int = 240) -> str:
    for encoding in ("utf-8", "cp932", "latin1"):
        try:
            text = data[:2000].decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = data[:2000].decode("latin1", "replace")

    text = "".join(ch if ch.isprintable() or ch in "\r\n\t" else "." for ch in text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def scan_archive(path: Path) -> list[SfaStream]:
    data = path.read_bytes()
    streams: list[SfaStream] = []
    for index, (offset, compressed_size, uncompressed) in enumerate(iter_gzip_streams(data)):
        kind, extension = classify(uncompressed)
        streams.append(
            SfaStream(
                index=index,
                offset=offset,
                compressed_size=compressed_size,
                uncompressed_size=len(uncompressed),
                sha1=hashlib.sha1(uncompressed).hexdigest(),
                kind=kind,
                extension=extension,
                sample=make_sample(uncompressed),
            )
        )
    return streams


def write_manifest(path: Path, archive: Path, streams: list[SfaStream]) -> None:
    payload = {
        "archive": str(archive),
        "streams": [asdict(stream) for stream in streams],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def safe_name(stream: SfaStream) -> str:
    return f"{stream.index:04d}_{stream.kind}{stream.extension}"
