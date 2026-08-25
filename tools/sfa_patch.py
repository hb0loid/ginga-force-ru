from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

from sfa_utils import decompress_gzip_member, gzip_pack_exact_size, scan_archive


def parse_replacement(value: str) -> tuple[int, Path]:
    if "=" not in value:
        raise argparse.ArgumentTypeError("replacement must be INDEX=PATH")
    index_text, path_text = value.split("=", 1)
    try:
        index = int(index_text, 10)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid stream index: {index_text}") from exc
    return index, Path(path_text)


def compact_lua(data: bytes) -> bytes:
    text = data.decode("utf-8")
    lines: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        if "\t--" in line:
            line = line.split("\t--", 1)[0].rstrip()
        lines.append(line.strip())
    return ("\n".join(lines) + "\n").encode("utf-8")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Patch selected gzip streams in a SnowFoxArcFine archive copy."
    )
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--replace",
        action="append",
        type=parse_replacement,
        required=True,
        metavar="INDEX=PATH",
        help="Replace a stream by index with uncompressed file bytes. Can be repeated.",
    )
    parser.add_argument(
        "--compact-lua",
        action="store_true",
        help="Strip full-line comments and blank lines from UTF-8 Lua replacements before packing.",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    streams = scan_archive(args.archive)
    stream_by_index = {stream.index: stream for stream in streams}
    replacements = dict(args.replace)
    replacement_bytes_by_index: dict[int, bytes] = {}
    patched = bytearray(args.archive.read_bytes())

    for index, source_path in sorted(replacements.items()):
        if index not in stream_by_index:
            raise SystemExit(f"stream index {index} does not exist in {args.archive}")
        if not source_path.exists():
            raise SystemExit(f"replacement file does not exist: {source_path}")

        stream = stream_by_index[index]
        replacement = source_path.read_bytes()
        if args.compact_lua:
            replacement = compact_lua(replacement)
        replacement_bytes_by_index[index] = replacement
        packed = gzip_pack_exact_size(replacement, stream.compressed_size)
        unpacked, used = decompress_gzip_member(packed)
        if unpacked != replacement or used != len(packed):
            raise SystemExit(f"packed replacement for stream {index} failed verification")

        print(
            f"{index:04d}: {source_path} -> "
            f"{len(replacement)} bytes raw, {len(packed)}/{stream.compressed_size} bytes packed"
        )
        if not args.dry_run:
            start = stream.offset
            patched[start : start + stream.compressed_size] = packed

    if args.dry_run:
        return 0

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(patched)

    rescanned = scan_archive(args.output)
    if len(rescanned) != len(streams):
        raise SystemExit(f"patched archive stream count changed: {len(rescanned)} != {len(streams)}")
    for index, source_path in sorted(replacements.items()):
        expected_sha1 = hashlib.sha1(replacement_bytes_by_index[index]).hexdigest()
        if rescanned[index].sha1 != expected_sha1:
            raise SystemExit(f"patched stream {index} does not match replacement after rescan")

    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
