from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sfa_utils import iter_gzip_streams, make_sample, scan_archive


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Find terms inside decompressed SFA gzip streams.")
    parser.add_argument("archives", nargs="+", type=Path)
    parser.add_argument("--term", action="append", required=True, help="Search term, can be repeated.")
    parser.add_argument("--encoding", default="utf-8", help="Encoding used to convert terms to bytes.")
    args = parser.parse_args()

    terms = [term.encode(args.encoding) for term in args.term]

    for archive in args.archives:
        data = archive.read_bytes()
        streams = scan_archive(archive)
        for index, (_, _, uncompressed) in enumerate(iter_gzip_streams(data)):
            hits = [args.term[i] for i, term in enumerate(terms) if term in uncompressed]
            if not hits:
                continue
            stream = streams[index]
            print(
                json.dumps(
                    {
                        "archive": str(archive),
                        "index": index,
                        "offset": stream.offset,
                        "kind": stream.kind,
                        "compressed_size": stream.compressed_size,
                        "uncompressed_size": stream.uncompressed_size,
                        "hits": hits,
                        "sample": make_sample(uncompressed, 500),
                    },
                    ensure_ascii=False,
                )
            )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
