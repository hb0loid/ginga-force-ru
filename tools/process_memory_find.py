from __future__ import annotations

import argparse
import ctypes
import re
import sys
from dataclasses import dataclass
from pathlib import Path


kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010
MEM_COMMIT = 0x1000
PAGE_NOACCESS = 0x01
PAGE_GUARD = 0x100
MAX_READ = 16 * 1024 * 1024


class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_void_p),
        ("AllocationBase", ctypes.c_void_p),
        ("AllocationProtect", ctypes.c_ulong),
        ("PartitionId", ctypes.c_ushort),
        ("RegionSize", ctypes.c_size_t),
        ("State", ctypes.c_ulong),
        ("Protect", ctypes.c_ulong),
        ("Type", ctypes.c_ulong),
    ]


kernel32.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
kernel32.OpenProcess.restype = ctypes.c_void_p
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
kernel32.CloseHandle.restype = ctypes.c_int
kernel32.VirtualQueryEx.argtypes = [
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.POINTER(MEMORY_BASIC_INFORMATION),
    ctypes.c_size_t,
]
kernel32.VirtualQueryEx.restype = ctypes.c_size_t
kernel32.ReadProcessMemory.argtypes = [
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_size_t),
]
kernel32.ReadProcessMemory.restype = ctypes.c_int


@dataclass(frozen=True)
class Needle:
    label: str
    encoding: str
    data: bytes


def open_process(pid: int) -> int:
    handle = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
    if not handle:
        raise OSError(ctypes.get_last_error(), f"OpenProcess failed for pid {pid}")
    return handle


def is_readable(info: MEMORY_BASIC_INFORMATION) -> bool:
    if info.State != MEM_COMMIT:
        return False
    if info.Protect & PAGE_GUARD:
        return False
    if info.Protect & PAGE_NOACCESS:
        return False
    return True


def printable_context(data: bytes, index: int, needle_size: int, *, radius: int = 96) -> str:
    start = max(0, index - radius)
    end = min(len(data), index + needle_size + radius)
    chunk = data[start:end]
    text = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
    return " ".join(text.split())


def safe_label(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("_")[:80] or "hit"


def dump_hit(
    dump_dir: Path | None,
    dump_radius: int,
    hit_number: int,
    absolute: int,
    needle: Needle,
    chunk: bytes,
    index: int,
) -> None:
    if dump_dir is None:
        return
    start = max(0, index - dump_radius)
    end = min(len(chunk), index + len(needle.data) + dump_radius)
    dump_dir.mkdir(parents=True, exist_ok=True)
    out = dump_dir / (
        f"{hit_number:04d}_0x{absolute:016X}_"
        f"{needle.encoding}_{safe_label(needle.label)}.bin"
    )
    out.write_bytes(chunk[start:end])


def scan_chunk(
    base: int,
    chunk: bytes,
    needles: list[Needle],
    limit: int,
    found: int,
    *,
    dump_dir: Path | None,
    dump_radius: int,
) -> int:
    for needle in needles:
        start = 0
        while True:
            index = chunk.find(needle.data, start)
            if index < 0:
                break
            found += 1
            absolute = base + index
            dump_hit(dump_dir, dump_radius, found, absolute, needle, chunk, index)
            print(
                f"0x{absolute:016X} {needle.encoding} "
                f"{needle.label!r} :: "
                f"{printable_context(chunk, index, len(needle.data))}"
            )
            if found >= limit:
                return found
            start = index + 1
    return found


def scan(
    pid: int,
    needles: list[Needle],
    limit: int,
    *,
    dump_dir: Path | None,
    dump_radius: int,
) -> int:
    handle = open_process(pid)
    found = 0
    overlap_size = max((len(needle.data) for needle in needles), default=1) - 1
    try:
        address = 0
        info = MEMORY_BASIC_INFORMATION()
        while kernel32.VirtualQueryEx(
            handle,
            ctypes.c_void_p(address),
            ctypes.byref(info),
            ctypes.sizeof(info),
        ):
            base = info.BaseAddress or 0
            size = info.RegionSize
            next_address = base + size

            if is_readable(info) and size:
                cursor = base
                remaining = size
                overlap = b""
                while remaining:
                    read_size = min(remaining, MAX_READ)
                    buffer = ctypes.create_string_buffer(read_size)
                    bytes_read = ctypes.c_size_t()
                    ok = kernel32.ReadProcessMemory(
                        handle,
                        ctypes.c_void_p(cursor),
                        buffer,
                        read_size,
                        ctypes.byref(bytes_read),
                    )
                    if ok and bytes_read.value:
                        chunk = overlap + buffer.raw[: bytes_read.value]
                        chunk_base = cursor - len(overlap)
                        found = scan_chunk(
                            chunk_base,
                            chunk,
                            needles,
                            limit,
                            found,
                            dump_dir=dump_dir,
                            dump_radius=dump_radius,
                        )
                        if found >= limit:
                            return found
                        overlap = chunk[-overlap_size:] if overlap_size else b""
                    else:
                        overlap = b""
                    cursor += read_size
                    remaining -= read_size

            if next_address <= address:
                break
            address = next_address
    finally:
        kernel32.CloseHandle(handle)
    return found


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Find strings in a live Windows process memory.")
    parser.add_argument("--pid", type=int, required=True)
    parser.add_argument("--term", action="append", required=True)
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--dump-dir", type=Path)
    parser.add_argument("--dump-radius", type=int, default=65536)
    parser.add_argument(
        "--both",
        action="store_true",
        help="Search both UTF-8 bytes and UTF-16LE bytes for every term.",
    )
    args = parser.parse_args()

    needles: list[Needle] = []
    for term in args.term:
        needles.append(Needle(term, "utf-8", term.encode("utf-8")))
        if args.both:
            needles.append(Needle(term, "utf-16le", term.encode("utf-16le")))

    found = scan(
        args.pid,
        needles,
        args.limit,
        dump_dir=args.dump_dir,
        dump_radius=args.dump_radius,
    )
    print(f"found={found}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
