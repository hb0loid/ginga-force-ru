"""Build reproducible per-character RVC datasets from extracted game voices."""
from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import wave
from pathlib import Path

import numpy as np


def audio_stats(path: Path) -> tuple[float, int, int, float, float]:
    with wave.open(str(path), "rb") as wav:
        frames = wav.getnframes()
        rate = wav.getframerate()
        channels = wav.getnchannels()
        samples = np.frombuffer(wav.readframes(frames), dtype="<i2").astype(np.float32)
        normalized = samples / 32768.0
        rms_db = float(20 * np.log10(np.sqrt(np.mean(normalized**2)) + 1e-12))
        clipped_ratio = float(np.mean(np.abs(normalized) >= 0.999))
        return frames / rate, rate, channels, rms_db, clipped_ratio


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--voices", type=Path, default=Path("extracted/voices"))
    parser.add_argument("--out", type=Path, default=Path("build/rvc/datasets"))
    parser.add_argument("--chars", nargs="+", default=["MA", "AL"])
    parser.add_argument("--min-seconds", type=float, default=0.8)
    parser.add_argument("--max-seconds", type=float, default=15.0)
    parser.add_argument("--min-rms-db", type=float, default=-30.0)
    parser.add_argument("--max-clipped-ratio", type=float, default=0.001)
    args = parser.parse_args()

    index_path = args.voices / "voices.csv"
    with index_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))

    report = {"source": str(args.voices.resolve()), "characters": {}}
    for char in args.chars:
        target = args.out / char
        if target.exists():
            shutil.rmtree(target)
        target.mkdir(parents=True)

        selected = []
        for row in rows:
            if row["char"] != char:
                continue
            source = args.voices / row["file"]
            seconds, rate, channels, rms_db, clipped_ratio = audio_stats(source)
            if not (args.min_seconds <= seconds <= args.max_seconds):
                continue
            if rms_db < args.min_rms_db or clipped_ratio > args.max_clipped_ratio:
                continue
            destination = target / source.name
            try:
                os.link(source, destination)
                method = "hardlink"
            except OSError:
                shutil.copy2(source, destination)
                method = "copy"
            selected.append({
                "cue": row["cue"],
                "file": source.as_posix(),
                "seconds": round(seconds, 3),
                "rate": rate,
                "channels": channels,
                "rms_db": round(rms_db, 3),
                "clipped_ratio": round(clipped_ratio, 6),
                "method": method,
            })

        duration = sum(item["seconds"] for item in selected)
        report["characters"][char] = {
            "files": len(selected),
            "seconds": round(duration, 3),
            "minutes": round(duration / 60, 3),
            "items": selected,
        }
        print(f"{char}: {len(selected)} files, {duration / 60:.2f} minutes")

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "manifest.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
