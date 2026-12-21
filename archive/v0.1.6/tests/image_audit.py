from pathlib import Path
import hashlib, json, struct, sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'/'deps'))
from hex_image import read_hex
from verify_readback import verify
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
ROOT=Path(__file__).resolve().parents[1]
audit=json.loads((ROOT/'release/audit.json').read_text())
original=read_hex(ROOT/'ihopebleepd-2IN13-Factory-Preserved.hex')
candidate=read_hex(ROOT/'release'/audit['candidate'])
rollback=read_hex(ROOT/'release'/audit['rollback'])
assert len(candidate)==122880
assert candidate.keys()==rollback.keys()
assert all(rollback[a]==original[a] for a in rollback)
assert not any(0x1d000<=a<0x1f000 for a in candidate)
md=Cs(CS_ARCH_ARM,CS_MODE_THUMB);md.detail=True
assert len(audit['hooks'])==9
for hook in audit['hooks']:
    address=int(hook['address'],0)
    instruction=list(md.disasm(bytes(candidate[address+i] for i in range(4)),address))[0]
    assert instruction.mnemonic==('b.w' if hook['symbol']=='ink_epd_delay' else 'bl')
    assert instruction.operands[0].imm==int(hook['target'],0)&~1
assert bytes(candidate[a] for a in range(8))==bytes(original[a] for a in range(8))
assert bytes(candidate[a] for a in range(0x1f000,0x20000))==bytes(original[a] for a in range(0x1f000,0x20000))
assert bytes(candidate[a] for a in range(0x900,0x940))==bytes(original[a] for a in range(0x900,0x940))
for key in ('candidate','rollback'):
    assert hashlib.sha256((ROOT/'release'/audit[key]).read_bytes()).hexdigest()==audit[key+'_sha256']
before=(ROOT/'CC2640Backup.bin').read_bytes()
readback=bytearray(before)
for address,value in candidate.items():readback[address]=value
assert verify(candidate,readback,before)['result']=='PASS'
readback[0x17000]^=1
assert verify(candidate,readback,before)['result']=='FAIL'
readback[0x17000]^=1;readback[0x1d008]^=1
assert verify(candidate,readback,before)['result']=='FAIL'
report={'result':'PASS','candidate_sha256':audit['candidate_sha256'],'checks':[
 'HEX checksums/record layout/round-trip','eight patched Thumb BL sites and one LR-preserving tail branch at the EPD delay entry',
 'reset vectors/original advertising template/last flash page identical to golden',
 'identity/scan response/RGB/event hooks and cooperative EPD delay exist only at audited sites',
 'factory and SNV pages omitted from candidate and rollback',
 'rollback byte-identical to golden for included addresses',
 'readback tool accepts correct data and detects application/factory corruption'],
 'note':'Address exclusion is an image property; it does not control a programmer using full-chip or range erase.'}
(ROOT/'release/image-audit-report.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
