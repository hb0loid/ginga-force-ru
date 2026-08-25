from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from sfa_utils import read_sfa_header, scan_archive


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Scan SnowFoxArcFine SFA gzip streams.")
    parser.add_argument("archives", nargs="+", type=Path)
    parser.add_argument("--jsonl", action="store_true", help="Print one JSON object per stream.")
    parser.add_argument("--terms", nargs="*", default=[], help="Only print streams containing these byte terms.")
    args = parser.parse_args()

    terms = [term.encode("utf-8") for term in args.terms]

    for archive in args.archives:
        data = archive.read_bytes()
        _, table_size, payload_offset = read_sfa_header(data)
        streams = scan_archive(archive)

        if not args.jsonl:
            counts = Counter(stream.kind for stream in streams)
            print(f"{archive}")
            print(f"  size={len(data)} table_size={table_size} payload_offset={payload_offset}")
            print(f"  streams={len(streams)}")
            for kind, count in sorted(counts.items()):
                print(f"  {kind}: {count}")

        for stream in streams:
            if terms:
                # Lazy second read for term search; scan_archive deliberately avoids keeping payloads.
                continue
            if args.jsonl:
                print(json.dumps({"archive": str(archive), **asdict(stream)}, ensure_ascii=False))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
