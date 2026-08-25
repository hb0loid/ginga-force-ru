"""Index every RIP-relative reference and call in the decrypted image.

Disassembles each .pdata function separately so instruction alignment is always
correct (a single linear sweep of .text desyncs on embedded data).

Writes build/xrefs.pkl: {'data': {target_rva: [(ins_rva, func_rva, mnem)]},
                         'calls': {callee_rva: [caller_rva...]},
                         'funcs': [(start, end)...]}
"""
import pickle, sys, os, collections, capstone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import func as F

DUMP = 'build/textdump/image_dump.bin'
OUT = 'build/xrefs.pkl'
TEXT_RVA, TEXT_END = 0x1000, 0x1000 + 0x43a037

def build():
    d = open(DUMP, 'rb').read()
    fns = [f for f in F.funcs() if TEXT_RVA <= f[0] < TEXT_END]
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    data = collections.defaultdict(list)
    calls = collections.defaultdict(list)
    RIP = capstone.x86.X86_REG_RIP
    MEM = capstone.x86.X86_OP_MEM
    IMM = capstone.x86.X86_OP_IMM
    for n, (s, e) in enumerate(fns):
        if e <= s or e - s > 0x20000:
            continue
        for ins in md.disasm(d[s:e], s):
            if ins.id == capstone.x86.X86_INS_CALL:
                for op in ins.operands:
                    if op.type == IMM:
                        calls[op.imm].append(ins.address)
            for op in ins.operands:
                if op.type == MEM and op.mem.base == RIP:
                    t = ins.address + ins.size + op.mem.disp
                    data[t].append((ins.address, s, ins.mnemonic))
        if n % 2000 == 0:
            print('  %d/%d functions' % (n, len(fns)), flush=True)
    os.makedirs('build', exist_ok=True)
    with open(OUT, 'wb') as f:
        pickle.dump({'data': dict(data), 'calls': dict(calls), 'funcs': fns}, f)
    print('functions: %d   data targets: %d   call targets: %d'
          % (len(fns), len(data), len(calls)))

if __name__ == '__main__':
    build()
