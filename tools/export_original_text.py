"""Export the original Ginga Force text corpus from canonical SFA archives.

The export is deliberately separate from ``extracted/``: it is small enough to
track in git and records the raw SHA-256 of every archive entry. Text files are
decoded from their shipped encoding and written as UTF-8 for diffing.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sfa2 import entry_crc, open_archive
from sfa2_extract import entry_bytes


ARCHIVE_NAMES = (
    "common.sfa",
    "data.sfa",
    "J4Credits.sfa",
    "J4EndingMonologue.sfa",
    "J4Opening.sfa",
    "stage_a.sfa",
    "stage_b.sfa",
    "stage_c.sfa",
    "stage_d.sfa",
    "stage_e.sfa",
    "stage_f.sfa",
    "stage_g.sfa",
    "stage_h.sfa",
    "stage_i.sfa",
    "stage_x.sfa",
    "stage_y.sfa",
    "stage_z.sfa",
)

ORIGINAL_BACKUPS = {
    "common.sfa": "common.sfa.bak-20260607-171740",
    "data.sfa": "data.sfa.bak-repacker-20260825-191349",
    "J4EndingMonologue.sfa": "J4EndingMonologue.sfa.bak-20260605-180130",
}

# These are editable source/config formats. LWS scene descriptions are textual
# too, but contain model animation data rather than strings shown to players.
TEXT_EXTENSIONS = {".csv", ".ini", ".lua", ".scx", ".txt"}
LANGUAGES = ("en-US", "ja-JP", "fr-FR", "de-DE")
LUA_TABLE_RE = re.compile(
    r'\["(?P<key>[^"]+)"\]\s*=\s*\[=\[(?P<text>.*?)\]=\]', re.DOTALL
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_archive(game_dir: Path, name: str) -> Path:
    backup = ORIGINAL_BACKUPS.get(name)
    if backup:
        path = game_dir / backup
        if not path.is_file():
            raise FileNotFoundError(f"required clean baseline is missing: {path}")
        return path
    path = game_dir / name
    if not path.is_file():
        raise FileNotFoundError(f"archive is missing: {path}")
    return path


def decode_text(data: bytes) -> tuple[str, str]:
    for encoding in ("utf-8-sig", "utf-8", "cp932"):
        try:
            text = data.decode(encoding)
            label = "utf-8-bom" if encoding == "utf-8-sig" and data.startswith(b"\xef\xbb\xbf") else encoding
            return text, label
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError("supported", data, 0, len(data), "not UTF-8 or CP932")


def safe_output_path(root: Path, archive_name: str, entry_name: str) -> Path:
    parts = PurePosixPath(entry_name.replace("\\", "/")).parts
    if not parts or any(part in ("", ".", "..") for part in parts):
        raise ValueError(f"unsafe archive path: {entry_name!r}")
    destination = root / Path(archive_name).stem
    for part in parts:
        destination /= part
    resolved_root = root.resolve()
    resolved_destination = destination.resolve()
    if resolved_root not in resolved_destination.parents:
        raise ValueError(f"archive path escapes output root: {entry_name!r}")
    return destination


def language_from_name(name: str) -> str:
    normalized = name.replace("\\", "/")
    for language in LANGUAGES:
        if language in normalized:
            return language
    return ""


def json_text(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def line_number(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def extract_cinema_strings(text: str) -> list[tuple[int, str, str]]:
    result: list[tuple[int, str, str]] = []

    for match in re.finditer(r"addString\([^\n]*?\[\[(.*?)\]\]\)", text, re.DOTALL):
        result.append((line_number(text, match.start()), "addString", match.group(1)))

    block_re = re.compile(
        r"cinema_sequence_item\s*=\s*CCinemaTextCommand\b(?P<body>.*?)"
        r"cinema_sequence:AddItem\(cinema_sequence_item\)",
        re.DOTALL,
    )
    name_re = re.compile(r"cinema_sequence_item\.Name\s*=\s*_T\(\[\[(.*?)\]\]\)", re.DOTALL)
    for block in block_re.finditer(text):
        name = name_re.search(block.group("body"))
        if name and name.group(1):
            result.append((line_number(text, block.start() + name.start()), "CinemaText.Name", name.group(1)))

    return sorted(result)


def write_tsv(path: Path, header: list[str], rows: list[list[object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def export(game_dir: Path, output_dir: Path) -> dict[str, int]:
    files_root = output_dir / "files"
    if files_root.exists():
        shutil.rmtree(files_root)
    files_root.mkdir(parents=True, exist_ok=True)

    archives_rows: list[list[object]] = []
    manifest_rows: list[list[object]] = []
    ui_rows: list[list[object]] = []
    scenario_rows: list[list[object]] = []
    words_rows: list[list[object]] = []
    cinema_rows: list[list[object]] = []
    exported_count = 0
    entry_count = 0

    for archive_name in ARCHIVE_NAMES:
        source = canonical_archive(game_dir, archive_name)
        archive_data = source.read_bytes()
        archive = open_archive(source)
        archives_rows.append(
            [archive_name, source.name, len(archive_data), sha256(archive_data), len(archive["entries"])]
        )

        for entry in archive["entries"]:
            raw = entry_bytes(archive, entry)
            if len(raw) != entry.f3:
                raise ValueError(
                    f"{archive_name}:{entry.name}: unpacked size {len(raw)} != {entry.f3}"
                )
            crc_ok = entry_crc(entry.name_raw, entry.f0, entry.f1, entry.f2, entry.f3) == entry.f4
            if not crc_ok:
                raise ValueError(f"{archive_name}:{entry.name}: invalid index CRC")

            normalized = entry.name.replace("\\", "/")
            extension = PurePosixPath(normalized).suffix.lower()
            exported = extension in TEXT_EXTENSIONS
            encoding = ""
            relative_output = ""
            text = ""
            if exported:
                text, encoding = decode_text(raw)
                destination = safe_output_path(files_root, archive_name, entry.name)
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_text(text, encoding="utf-8", newline="")
                relative_output = destination.relative_to(output_dir).as_posix()
                exported_count += 1

                language = language_from_name(normalized)
                lower_name = normalized.lower()
                if archive_name == "data.sfa" and re.fullmatch(r"txt/[^/]+\.lua", lower_name):
                    if "scenario_" not in lower_name:
                        for match in LUA_TABLE_RE.finditer(text):
                            ui_rows.append(
                                [language, match.group("key"), json_text(match.group("text")), relative_output]
                            )
                if archive_name == "data.sfa" and "/scenario_" in lower_name:
                    for match in LUA_TABLE_RE.finditer(text):
                        scenario_rows.append(
                            [language, match.group("key"), json_text(match.group("text")), relative_output]
                        )
                if archive_name == "data.sfa" and "/words_" in lower_name:
                    for number, line in enumerate(text.splitlines(), 1):
                        if not line or line.startswith(";") or "," not in line:
                            continue
                        key, value = line.split(",", 1)
                        words_rows.append([language, key, json_text(value), number, relative_output])
                if archive_name in {"J4Credits.sfa", "J4EndingMonologue.sfa", "J4Opening.sfa"}:
                    for source_line, kind, value in extract_cinema_strings(text):
                        cinema_rows.append(
                            [archive_name, language, normalized, source_line, kind, json_text(value)]
                        )

            manifest_rows.append(
                [
                    archive_name,
                    normalized,
                    entry.f0,
                    entry.f1,
                    f"0x{entry.f2:08x}",
                    entry.f3,
                    f"0x{entry.f4:08x}",
                    sha256(raw),
                    "yes" if exported else "no",
                    encoding,
                    relative_output,
                ]
            )
            entry_count += 1

    write_tsv(
        output_dir / "archives.tsv",
        ["archive", "canonical_source", "archive_bytes", "archive_sha256", "entries"],
        archives_rows,
    )
    write_tsv(
        output_dir / "manifest.tsv",
        [
            "archive",
            "entry",
            "offset",
            "stored_size",
            "flags",
            "unpacked_size",
            "index_crc",
            "raw_sha256",
            "text_exported",
            "source_encoding",
            "output",
        ],
        manifest_rows,
    )
    write_tsv(output_dir / "ui_text.tsv", ["language", "key", "text_json", "source"], ui_rows)
    write_tsv(
        output_dir / "scenario_text.tsv",
        ["language", "key", "text_json", "source"],
        scenario_rows,
    )
    write_tsv(
        output_dir / "words_text.tsv",
        ["language", "key", "text_json", "source_line", "source"],
        words_rows,
    )
    write_tsv(
        output_dir / "cinema_text.tsv",
        ["archive", "language", "entry", "source_line", "kind", "text_json"],
        cinema_rows,
    )

    return {
        "archives": len(archives_rows),
        "entries": entry_count,
        "text_files": exported_count,
        "ui_rows": len(ui_rows),
        "scenario_rows": len(scenario_rows),
        "words_rows": len(words_rows),
        "cinema_rows": len(cinema_rows),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--game-dir",
        type=Path,
        default=Path(r"C:\Program Files (x86)\Steam\steamapps\common\GingaForce"),
    )
    parser.add_argument("--output", type=Path, default=Path("source_text"))
    args = parser.parse_args()
    stats = export(args.game_dir.resolve(), args.output.resolve())
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
