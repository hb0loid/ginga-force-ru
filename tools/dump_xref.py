"""Find RIP-relative references to given RVAs inside the dumped (decrypted) image."""
import sys, capstone, collections

DUMP = 'build/textdump/image_dump.bin'
TEXT_RVA, TEXT_SIZE = 0x1000, 0x43a037

def load():
    d = open(DUMP, 'rb').read()
    base = int(open('build/textdump/base.txt').read().split()[0])
    return d, base

def scan(targets):
    """targets: set of RVAs. -> {rva: [(ins_rva, mnemonic, op_str)]}"""
    d, base = load()
    text = d[TEXT_RVA:TEXT_RVA+TEXT_SIZE]
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    found = collections.defaultdict(list)
    tset = set(targets)
    # linear sweep from section start; good enough for MSVC code
    for ins in md.disasm(text, TEXT_RVA):
        for op in ins.operands:
            if op.type == capstone.x86.X86_OP_MEM and op.mem.base == capstone.x86.X86_REG_RIP:
                tgt = ins.address + ins.size + op.mem.disp
                if tgt in tset:
                    found[tgt].append((ins.address, ins.mnemonic, ins.op_str))
    return found

def disasm_at(rva, count=60, back=0):
    d, base = load()
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    start = rva - back
    out = []
    for i, ins in enumerate(md.disasm(d[start:start+count*8], start)):
        out.append('  %08x  %-9s %s' % (ins.address, ins.mnemonic, ins.op_str))
        if i >= count: break
    return '\n'.join(out)

if __name__ == '__main__':
    names = {0x48e858:'SnowFoxArcFine', 0x48e868:'SnowFoxArchiveEntry',
             0x48e9f0:'invalid archive file entry header',
             0x48e9c0:'file entry CRC error'}
    f = scan(names)
    for rva, nm in names.items():
        print('%-36s rva=0x%x  xrefs=%d' % (nm, rva, len(f.get(rva, []))))
        for a, m, o in f.get(rva, [])[:6]:
            print('     at 0x%08x  %s %s' % (a, m, o))
