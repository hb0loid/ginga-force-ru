"""Locate and disassemble functions in the decrypted image using .pdata bounds."""
import struct, sys, capstone, bisect

EXE = r"C:\Program Files (x86)\Steam\steamapps\common\GingaForce\GingaForce_x64_Release.exe"
PDATA_RAW, PDATA_SIZE = 0x60be00, 0x30600

def funcs():
    e = open(EXE, 'rb').read()
    out = []
    for o in range(PDATA_RAW, PDATA_RAW + PDATA_SIZE, 12):
        b, en, u = struct.unpack_from('<III', e, o)
        if b == 0 and en == 0:
            continue
        out.append((b, en))
    out.sort()
    return out

_F = None
def find(rva):
    global _F
    if _F is None:
        _F = funcs()
    starts = [f[0] for f in _F]
    i = bisect.bisect_right(starts, rva) - 1
    if i >= 0 and _F[i][0] <= rva < _F[i][1]:
        return _F[i]
    return None

def dis(start, end, dump='build/textdump/image_dump.bin', maxi=400):
    d = open(dump, 'rb').read()
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    lines = []
    for i, ins in enumerate(md.disasm(d[start:end], start)):
        c = ''
        for op in ins.operands:
            if op.type == capstone.x86.X86_OP_MEM and op.mem.base == capstone.x86.X86_REG_RIP:
                t = ins.address + ins.size + op.mem.disp
                s = d[t:t+60].split(b'\0')[0]
                if 4 <= len(s) <= 58 and all(32 <= c2 < 127 for c2 in s):
                    c = '   ; "%s"' % s.decode()
                else:
                    c = '   ; rva 0x%x' % t
        if ins.mnemonic == 'call':
            c += '   ; -> %s' % ins.op_str
        lines.append('  %08x  %-8s %-42s%s' % (ins.address, ins.mnemonic, ins.op_str, c))
        if i >= maxi:
            lines.append('  ... truncated')
            break
    return '\n'.join(lines)

if __name__ == '__main__':
    rva = int(sys.argv[1], 16)
    f = find(rva)
    if not f:
        print('no .pdata entry covering 0x%x' % rva); sys.exit(1)
    print('function 0x%x - 0x%x  (size %d)' % (f[0], f[1], f[1]-f[0]))
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 400
    print(dis(f[0], f[1], maxi=n))
