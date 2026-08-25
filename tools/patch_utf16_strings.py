from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def load_patches(path: Path) -> list[tuple[str, str]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    patches = payload["patches"] if isinstance(payload, dict) else payload
    return [(item["old"], item["new"]) for item in patches]


def patch_string(data: bytearray, old: str, new: str) -> int:
    old_bytes = old.encode("utf-16le")
    new_bytes = new.encode("utf-16le")
    if len(new_bytes) > len(old_bytes):
        raise ValueError(f"replacement is longer than source: {old!r} -> {new!r}")

    pattern = old_bytes + b"\x00\x00"
    replacement = new_bytes + (b"\x00" * (len(old_bytes) - len(new_bytes)))

    count = 0
    pos = 0
    while True:
        found = data.find(pattern, pos)
        if found < 0:
            break
        data[found : found + len(old_bytes)] = replacement
        count += 1
        pos = found + len(old_bytes) + 2
    return count


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Patch null-terminated UTF-16LE strings in-place.")
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--patches", type=Path, required=True)
    args = parser.parse_args()

    data = bytearray(args.input.read_bytes())
    for old, new in load_patches(args.patches):
        count = patch_string(data, old, new)
        print(f"{old!r} -> {new!r}: {count} hit(s)")
        if count == 0:
            raise SystemExit(f"missing source string: {old!r}")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(data)
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
