"""Dump a module's in-memory (decrypted) sections from a running process.

The shipped EXE has its .text encrypted by the Steam DRM wrapper, so static
disassembly is impossible. The loader decrypts it in memory at startup; this
reads it back so the archive code can be analysed.

Usage:  python tools/dump_text_section.py --pid <pid> --out build\textdump
"""
import argparse, ctypes, ctypes.wintypes as w, os, sys

k32 = ctypes.WinDLL('kernel32', use_last_error=True)
psapi = ctypes.WinDLL('psapi', use_last_error=True)

PROCESS_VM_READ = 0x0010
PROCESS_QUERY_INFORMATION = 0x0400
LIST_MODULES_ALL = 0x03

# Explicit signatures: without them ctypes truncates 64-bit handles/addresses.
k32.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
k32.OpenProcess.restype = w.HANDLE
k32.ReadProcessMemory.argtypes = [w.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                  ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.ReadProcessMemory.restype = w.BOOL
psapi.EnumProcessModulesEx.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD,
                                       ctypes.POINTER(w.DWORD), w.DWORD]
psapi.EnumProcessModulesEx.restype = w.BOOL
psapi.GetModuleFileNameExW.argtypes = [w.HANDLE, ctypes.c_void_p, w.LPWSTR, w.DWORD]
psapi.GetModuleFileNameExW.restype = w.DWORD
psapi.GetModuleInformation.argtypes = [w.HANDLE, ctypes.c_void_p, ctypes.c_void_p, w.DWORD]
psapi.GetModuleInformation.restype = w.BOOL


class MODULEINFO(ctypes.Structure):
    _fields_ = [('lpBaseOfDll', ctypes.c_void_p),
                ('SizeOfImage', w.DWORD),
                ('EntryPoint', ctypes.c_void_p)]

def open_proc(pid):
    h = k32.OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_INFORMATION, False, pid)
    if not h:
        raise OSError('OpenProcess failed: %d' % ctypes.get_last_error())
    return h

def find_module(h, want):
    arr = (ctypes.c_void_p * 2048)()
    need = w.DWORD()
    if not psapi.EnumProcessModulesEx(h, ctypes.byref(arr), ctypes.sizeof(arr),
                                      ctypes.byref(need), LIST_MODULES_ALL):
        raise OSError('EnumProcessModulesEx failed: %d' % ctypes.get_last_error())
    n = need.value // ctypes.sizeof(ctypes.c_void_p)
    for i in range(n):
        buf = ctypes.create_unicode_buffer(512)
        psapi.GetModuleFileNameExW(h, ctypes.c_void_p(arr[i]), buf, 512)
        if os.path.basename(buf.value).lower() == want.lower():
            mi = MODULEINFO()
            psapi.GetModuleInformation(h, ctypes.c_void_p(arr[i]), ctypes.byref(mi), ctypes.sizeof(mi))
            return int(mi.lpBaseOfDll), int(mi.SizeOfImage), buf.value
    return None

def read(h, addr, size, chunk=0x10000):
    out = bytearray()
    got = ctypes.c_size_t()
    for off in range(0, size, chunk):
        n = min(chunk, size - off)
        buf = ctypes.create_string_buffer(n)
        if k32.ReadProcessMemory(h, ctypes.c_void_p(addr + off), buf, n, ctypes.byref(got)):
            out += buf.raw[:got.value]
        else:
            out += b'\0' * n           # unreadable page -> keep layout aligned
    return bytes(out)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pid', type=int, required=True)
    ap.add_argument('--module', default='GingaForce_x64_Release.exe')
    ap.add_argument('--out', required=True)
    a = ap.parse_args()

    h = open_proc(a.pid)
    m = find_module(h, a.module)
    if not m:
        print('module %s not found in pid %d' % (a.module, a.pid)); return 1
    base, size, path = m
    print('module %s' % path)
    print('base 0x%x  size 0x%x' % (base, size))
    os.makedirs(a.out, exist_ok=True)
    img = read(h, base, size)
    dst = os.path.join(a.out, 'image_dump.bin')
    with open(dst, 'wb') as f:
        f.write(img)
    print('wrote %s (%d bytes)' % (dst, len(img)))
    with open(os.path.join(a.out, 'base.txt'), 'w') as f:
        f.write('%d\n%d\n' % (base, size))
    return 0

if __name__ == '__main__':
    sys.exit(main())
