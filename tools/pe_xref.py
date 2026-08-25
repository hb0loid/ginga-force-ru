"""Find RIP-relative references to given file offsets / strings in a PE."""
import sys, pefile, capstone, re

def load(path):
    pe = pefile.PE(path, fast_load=True)
    base = pe.OPTIONAL_HEADER.ImageBase
    secs = []
    for s in pe.sections:
        secs.append((s.Name.rstrip(b'\0').decode(), s.PointerToRawData,
                     s.SizeOfRawData, s.VirtualAddress, s.Misc_VirtualSize))
    return pe, base, secs

def off2va(secs, base, off):
    for n, praw, sraw, rva, vsz in secs:
        if praw <= off < praw + sraw:
            return base + rva + (off - praw)
    return None

def va2off(secs, base, va):
    r = va - base
    for n, praw, sraw, rva, vsz in secs:
        if rva <= r < rva + max(sraw, vsz):
            return praw + (r - rva)
    return None

def xrefs(path, targets):
    """targets: list of VAs. Returns {va: [instruction addresses]}"""
    pe, base, secs = load(path)
    data = open(path, 'rb').read()
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    tset = set(targets)
    found = {t: [] for t in targets}
    for n, praw, sraw, rva, vsz in secs:
        if n not in ('.text',):
            continue
        code = data[praw:praw+sraw]
        va0 = base + rva
        for ins in md.disasm(code, va0):
            for op in ins.operands:
                if op.type == capstone.x86.X86_OP_MEM and op.mem.base == capstone.x86.X86_REG_RIP:
                    tgt = ins.address + ins.size + op.mem.disp
                    if tgt in tset:
                        found[tgt].append((ins.address, ins.mnemonic, ins.op_str))
    return pe, base, secs, found

if __name__ == '__main__':
    path = sys.argv[1]
    pe, base, secs = load(path)
    print('ImageBase 0x%x' % base)
    for s in secs:
        print('  %-8s raw=0x%-8x size=0x%-8x rva=0x%-8x vsz=0x%x' % s)
