from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sfa_utils import iter_gzip_streams, safe_name, scan_archive, write_manifest


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Extract gzip streams from a SnowFoxArcFine archive.")
    parser.add_argument("archive", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--kinds", nargs="*", help="Only extract these detected kinds.")
    parser.add_argument("--indices", nargs="*", type=int, help="Only extract these stream indices.")
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)

    data = args.archive.read_bytes()
    streams = scan_archive(args.archive)
    stream_by_index = {stream.index: stream for stream in streams}
    wanted_kinds = set(args.kinds or [])
    wanted_indices = set(args.indices or [])

    for index, (_, _, uncompressed) in enumerate(iter_gzip_streams(data)):
        stream = stream_by_index[index]
        if wanted_kinds and stream.kind not in wanted_kinds:
            continue
        if wanted_indices and stream.index not in wanted_indices:
            continue
        (args.output_dir / safe_name(stream)).write_bytes(uncompressed)

    write_manifest(args.output_dir / "manifest.json", args.archive, streams)
    print(f"extracted manifest and selected streams to {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
