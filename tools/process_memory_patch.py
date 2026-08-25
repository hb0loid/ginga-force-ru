from __future__ import annotations

import argparse
import csv
import ctypes
import re
import sys
from dataclasses import dataclass
from pathlib import Path


kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
psapi = ctypes.WinDLL("psapi", use_last_error=True)

PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_OPERATION = 0x0008
PROCESS_VM_READ = 0x0010
PROCESS_VM_WRITE = 0x0020
MEM_COMMIT = 0x1000
MEM_PRIVATE = 0x20000
MEM_IMAGE = 0x1000000
PAGE_NOACCESS = 0x01
PAGE_GUARD = 0x100
PAGE_EXECUTE_READWRITE = 0x40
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


class MODULEINFO(ctypes.Structure):
    _fields_ = [
        ("lpBaseOfDll", ctypes.c_void_p),
        ("SizeOfImage", ctypes.c_ulong),
        ("EntryPoint", ctypes.c_void_p),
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
kernel32.WriteProcessMemory.argtypes = [
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_size_t),
]
kernel32.WriteProcessMemory.restype = ctypes.c_int
kernel32.VirtualProtectEx.argtypes = [
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.c_ulong,
    ctypes.POINTER(ctypes.c_ulong),
]
kernel32.VirtualProtectEx.restype = ctypes.c_int
psapi.EnumProcessModules.argtypes = [
    ctypes.c_void_p,
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.c_ulong,
    ctypes.POINTER(ctypes.c_ulong),
]
psapi.EnumProcessModules.restype = ctypes.c_int
psapi.GetModuleInformation.argtypes = [
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.POINTER(MODULEINFO),
    ctypes.c_ulong,
]
psapi.GetModuleInformation.restype = ctypes.c_int


@dataclass(frozen=True)
class PatchSpec:
    source: str
    replacement: str
    note: str


@dataclass(frozen=True)
class EncodedPatch:
    spec: PatchSpec
    encoding: str
    source: bytes
    replacement: bytes


def safe_label(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def open_process(pid: int) -> int:
    access = PROCESS_QUERY_INFORMATION | PROCESS_VM_OPERATION | PROCESS_VM_READ | PROCESS_VM_WRITE
    handle = kernel32.OpenProcess(access, False, pid)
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


def main_image_range(handle: int) -> tuple[int, int] | None:
    module = ctypes.c_void_p()
    needed = ctypes.c_ulong()
    ok = psapi.EnumProcessModules(
        handle,
        ctypes.byref(module),
        ctypes.sizeof(module),
        ctypes.byref(needed),
    )
    if not ok or not module.value:
        return None

    info = MODULEINFO()
    ok = psapi.GetModuleInformation(
        handle,
        module,
        ctypes.byref(info),
        ctypes.sizeof(info),
    )
    if not ok or not info.lpBaseOfDll or not info.SizeOfImage:
        return None

    base = int(info.lpBaseOfDll)
    return base, base + int(info.SizeOfImage)


def should_scan(
    info: MEMORY_BASIC_INFORMATION,
    *,
    include_image: bool,
    include_main_image: bool,
    main_range: tuple[int, int] | None,
) -> bool:
    if not is_readable(info):
        return False
    if include_image:
        return True
    if info.Type == MEM_PRIVATE:
        return True
    if include_main_image and info.Type == MEM_IMAGE and main_range:
        allocation_base = info.AllocationBase or 0
        return main_range[0] <= allocation_base < main_range[1]
    return False


def decode_cell(value: str) -> str:
    if "\\" not in value:
        return value
    return value.encode("utf-8").decode("unicode_escape")


def load_specs(path: Path) -> list[PatchSpec]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        sample = handle.read(4096)
        handle.seek(0)
        delimiter = "\t" if "\t" in sample else ","
        reader = csv.DictReader(handle, delimiter=delimiter)
        required = {"source", "replacement"}
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            raise ValueError(f"{path} must have source and replacement columns")
        specs = [
            PatchSpec(
                source=decode_cell(row.get("source") or ""),
                replacement=decode_cell(row.get("replacement") or ""),
                note=row.get("note") or "",
            )
            for row in reader
            if row.get("source")
        ]
    return specs


def encode_specs(specs: list[PatchSpec], encodings: list[str]) -> list[EncodedPatch]:
    patches: list[EncodedPatch] = []
    for spec in specs:
        for encoding in encodings:
            source = spec.source.encode(encoding)
            replacement = spec.replacement.encode(encoding)
            if source == replacement:
                continue
            if len(replacement) > len(source):
                raise ValueError(
                    f"replacement is longer than source for {encoding}: "
                    f"{spec.source!r} -> {spec.replacement!r}"
                )
            patches.append(
                EncodedPatch(
                    spec=spec,
                    encoding=encoding,
                    source=source,
                    replacement=replacement + (b"\x00" * (len(source) - len(replacement))),
                )
            )
    return sorted(patches, key=lambda patch: len(patch.source), reverse=True)


def write_bytes(handle: int, address: int, data: bytes, *, dry_run: bool) -> bool:
    if dry_run:
        return True

    old_protect = ctypes.c_ulong()
    protect_ok = kernel32.VirtualProtectEx(
        handle,
        ctypes.c_void_p(address),
        len(data),
        PAGE_EXECUTE_READWRITE,
        ctypes.byref(old_protect),
    )

    buffer = ctypes.create_string_buffer(data)
    written = ctypes.c_size_t()
    ok = kernel32.WriteProcessMemory(
        handle,
        ctypes.c_void_p(address),
        buffer,
        len(data),
        ctypes.byref(written),
    )

    if protect_ok:
        ignored = ctypes.c_ulong()
        kernel32.VirtualProtectEx(
            handle,
            ctypes.c_void_p(address),
            len(data),
            old_protect.value,
            ctypes.byref(ignored),
        )

    return bool(ok and written.value == len(data))


def patch_chunk(
    handle: int,
    base: int,
    chunk: bytes,
    pattern: re.Pattern[bytes],
    patches_by_source: dict[bytes, list[EncodedPatch]],
    counts: dict[tuple[str, str], int],
    seen: set[tuple[str, int]],
    *,
    limit_per_patch: int,
    total_limit: int,
    dry_run: bool,
) -> tuple[int, int]:
    found = 0
    written = 0
    for match in pattern.finditer(chunk):
        for patch in patches_by_source.get(match.group(0), []):
            key = (patch.spec.source, patch.encoding)
            if counts.get(key, 0) >= limit_per_patch:
                continue
            index = match.start()
            absolute = base + index
            seen_key = (patch.encoding, absolute)
            if seen_key in seen:
                continue
            seen.add(seen_key)
            found += 1
            ok = write_bytes(handle, absolute, patch.replacement, dry_run=dry_run)
            if ok:
                written += 1
                counts[key] = counts.get(key, 0) + 1
            status = "dry" if dry_run else "ok" if ok else "fail"
            print(
                f"{status} 0x{absolute:016X} {patch.encoding} "
                f"{safe_label(patch.spec.source)!r} -> {patch.spec.replacement!r}"
            )
            if written >= total_limit:
                return found, written
    return found, written


def patch_process(
    pid: int,
    patches: list[EncodedPatch],
    *,
    limit_per_patch: int,
    total_limit: int,
    include_image: bool,
    include_main_image: bool,
    dry_run: bool,
) -> tuple[int, int]:
    handle = open_process(pid)
    counts: dict[tuple[str, str], int] = {}
    seen: set[tuple[str, int]] = set()
    total_found = 0
    total_written = 0
    overlap_size = max((len(patch.source) for patch in patches), default=1) - 1
    sources = sorted({patch.source for patch in patches}, key=len, reverse=True)
    pattern = re.compile(b"|".join(re.escape(source) for source in sources))
    patches_by_source: dict[bytes, list[EncodedPatch]] = {}
    for patch in patches:
        patches_by_source.setdefault(patch.source, []).append(patch)
    image_range = main_image_range(handle) if include_main_image else None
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

            if should_scan(
                info,
                include_image=include_image,
                include_main_image=include_main_image,
                main_range=image_range,
            ) and size:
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
                        found, written = patch_chunk(
                            handle,
                            chunk_base,
                            chunk,
                            pattern,
                            patches_by_source,
                            counts,
                            seen,
                            limit_per_patch=limit_per_patch,
                            total_limit=total_limit - total_written,
                            dry_run=dry_run,
                        )
                        total_found += found
                        total_written += written
                        if total_written >= total_limit:
                            return total_found, total_written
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
    return total_found, total_written


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Patch equal-or-shorter strings in live process memory.")
    parser.add_argument("--pid", type=int, required=True)
    parser.add_argument("--patches", type=Path, required=True)
    parser.add_argument("--limit-per-patch", type=int, default=50)
    parser.add_argument("--total-limit", type=int, default=500)
    parser.add_argument(
        "--include-image",
        action="store_true",
        help="Also scan mapped image sections. Default scans private heap memory only.",
    )
    parser.add_argument(
        "--include-main-image",
        action="store_true",
        help="Also scan the main executable image mapped into this process.",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--both",
        action="store_true",
        help="Patch both UTF-8 and UTF-16LE forms for every source string.",
    )
    parser.add_argument(
        "--encoding",
        action="append",
        choices=("utf-8", "utf-16le"),
        help="Patch a specific encoding. Can be passed more than once. Overrides --both.",
    )
    args = parser.parse_args()

    if args.encoding:
        encodings = args.encoding
    else:
        encodings = ["utf-8", "utf-16le"] if args.both else ["utf-8"]
    specs = load_specs(args.patches)
    patches = encode_specs(specs, encodings)
    found, written = patch_process(
        args.pid,
        patches,
        limit_per_patch=args.limit_per_patch,
        total_limit=args.total_limit,
        include_image=args.include_image,
        include_main_image=args.include_main_image,
        dry_run=args.dry_run,
    )
    print(f"found={found} written={written} dry_run={args.dry_run}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
