from pathlib import Path
import sys, struct, re
sys.path.insert(0, str(Path(__file__).resolve().parent / 'deps'))
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
ROOT = Path(__file__).resolve().parents[1]
b = (ROOT/'upstream/ihope-golden.bin').read_bytes()
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
md.detail = True
if len(sys.argv)>1 and sys.argv[1]=='refs':
    for arg in sys.argv[2:]:
        n=int(arg,0); needle=struct.pack('<I',n)
        print(hex(n),'word refs:', ' '.join(hex(m.start()) for m in re.finditer(re.escape(needle),b)))
    raise SystemExit
if len(sys.argv)>1 and sys.argv[1]=='calls':
    targets=set(int(a,0)&~1 for a in sys.argv[2:])
    for start,end in [(0x1000,0x16b88),(0x1f000,0x1f68c)]:
        for pos in range(start,end,2):
            seq=list(md.disasm(b[pos:pos+4],pos,count=1))
            if seq and seq[0].mnemonic in ('bl','b.w') and seq[0].operands[0].imm in targets:
                print(hex(pos),seq[0].mnemonic,seq[0].op_str)
    raise SystemExit
start=int(sys.argv[1],0) if len(sys.argv)>1 else 0xb000
end=int(sys.argv[2],0) if len(sys.argv)>2 else start+0x200
for ins in md.disasm(b[start:end],start):
    extra=''
    if ins.mnemonic.startswith('ldr') and len(ins.operands)>1 and ins.operands[1].type==3 and md.reg_name(ins.operands[1].mem.base)=='pc':
        at=((ins.address+4)&~3)+ins.operands[1].mem.disp
        if at+4<=len(b): extra=' ; ['+hex(at)+']='+hex(struct.unpack_from('<I',b,at)[0])
    print(f'{ins.address:06x} {ins.bytes.hex():10} {ins.mnemonic:8} {ins.op_str}{extra}')
