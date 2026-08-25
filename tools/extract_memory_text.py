from __future__ import annotations

import argparse
import csv
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path


MENU_RE = re.compile(
    r"(TopMenuForm|StoryForm|DataLoadForm|OptionsForm|GalleryForm|"
    r"FighterSelectForm|EquipmentForm|ResultForm|ReplayForm|RankingForm|"
    r"Begin story mode|Select save data|Change display|MAIN MENU|STORY MODE|"
    r"SCORE ATTACK|GALLERY MODE|OPTIONS|DATA LOAD|DISPLAY|RESOLUTION|"
    r"GRAPHICS|SCREEN|SOUND|CONTROLS|KEYBOARD|Clear Rate|Division Budget)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Hit:
    text: str
    encoding: str
    file: str
    offset: int


def is_useful_text(text: str, min_len: int) -> bool:
    text = text.strip("\r\n\t ")
    if len(text) < min_len:
        return False
    if len(text) > 240:
        return False
    printable = sum(ch.isprintable() or ch in "\r\n\t" for ch in text)
    if printable / len(text) < 0.92:
        return False
    if "\ufffd" in text:
        return False
    if text.count("\\") > 8:
        return False
    return any(ch.isalnum() for ch in text)


def iter_utf8_cstrings(data: bytes, min_len: int) -> list[tuple[int, str]]:
    hits: list[tuple[int, str]] = []
    start = 0
    for match in re.finditer(rb"\x00+", data):
        chunk = data[start : match.start()]
        if len(chunk) >= min_len:
            try:
                text = chunk.decode("utf-8")
            except UnicodeDecodeError:
                text = ""
            if is_useful_text(text, min_len):
                hits.append((start, text.strip()))
        start = match.end()

    chunk = data[start:]
    if len(chunk) >= min_len:
        try:
            text = chunk.decode("utf-8")
        except UnicodeDecodeError:
            text = ""
        if is_useful_text(text, min_len):
            hits.append((start, text.strip()))
    return hits


def iter_utf16le_strings(data: bytes, min_chars: int) -> list[tuple[int, str]]:
    hits: list[tuple[int, str]] = []
    # Conservative ASCII-range UTF-16LE strings are enough for the forms we are
    # tracking here, and avoid many false positives in raw memory pages.
    pattern = rb"(?:(?:[\x20-\x7e])\x00){" + str(min_chars).encode("ascii") + rb",}"
    for match in re.finditer(pattern, data):
        try:
            text = match.group(0).decode("utf-16le")
        except UnicodeDecodeError:
            continue
        if is_useful_text(text, min_chars):
            hits.append((match.start(), text.strip()))
    return hits


def classify(text: str) -> str:
    if "." in text and " " not in text and re.fullmatch(r"[A-Za-z0-9_.()]+", text):
        return "key"
    if text.isupper() and any(ch.isalpha() for ch in text):
        return "caption"
    if text.endswith((".", "!", "?", ":")) or " " in text:
        return "phrase"
    return "string"


def collect(paths: list[Path], min_len: int) -> list[Hit]:
    hits: list[Hit] = []
    for path in paths:
        data = path.read_bytes()
        for offset, text in iter_utf8_cstrings(data, min_len):
            hits.append(Hit(text=text, encoding="utf-8", file=path.name, offset=offset))
        for offset, text in iter_utf16le_strings(data, min_len):
            hits.append(Hit(text=text, encoding="utf-16le", file=path.name, offset=offset))
    return hits


def write_tsv(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()), delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)


def summarize(hits: list[Hit]) -> list[dict[str, object]]:
    counts = Counter((hit.text, hit.encoding) for hit in hits)
    first: dict[tuple[str, str], Hit] = {}
    files: dict[tuple[str, str], set[str]] = defaultdict(set)
    for hit in hits:
        key = (hit.text, hit.encoding)
        first.setdefault(key, hit)
        files[key].add(hit.file)

    rows: list[dict[str, object]] = []
    for (text, encoding), count in counts.most_common():
        hit = first[(text, encoding)]
        rows.append(
            {
                "category": classify(text),
                "encoding": encoding,
                "count": count,
                "files": len(files[(text, encoding)]),
                "first_file": hit.file,
                "first_offset": f"0x{hit.offset:X}",
                "text": text,
            }
        )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract readable strings from memory dump files.")
    parser.add_argument("dump_dir", type=Path)
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--min-len", type=int, default=3)
    args = parser.parse_args()

    paths = sorted(args.dump_dir.glob("*.bin"))
    if not paths:
        raise SystemExit(f"no .bin files found in {args.dump_dir}")

    hits = collect(paths, args.min_len)
    rows = summarize(hits)
    write_tsv(args.out_dir / "memory_strings.tsv", rows)

    menu_rows = [row for row in rows if MENU_RE.search(str(row["text"]))]
    if menu_rows:
        write_tsv(args.out_dir / "menu_candidates.tsv", menu_rows)

    print(f"files={len(paths)} hits={len(hits)} unique={len(rows)} menu={len(menu_rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
