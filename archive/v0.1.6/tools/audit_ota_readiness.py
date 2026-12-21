from pathlib import Path
import argparse,hashlib,json,re,struct
from hex_image import read_hex

ROOT=Path(__file__).resolve().parents[1]
PAGE=0x1000
FLASH_END=0x20000
EXTENSION_START=0x17000
EXTENSION_LIMIT=0x1d000
PROTECTED_RANGES=[(0x1d000,0x1e000),(0x1e000,0x1f000)]
CCFG_FIELDS={'BL_CONFIG':0x1ffd8,'ERASE_CONF':0x1ffdc,'IMAGE_VALID_CONF':0x1ffec,'CCFG_PROT_31_0':0x1fff0}

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def word(memory,address):return int.from_bytes(bytes(memory[address+i] for i in range(4)),'little')
def source(path):
    if not path.exists():return None
    return {'path':path.relative_to(ROOT).as_posix(),'bytes':path.stat().st_size,'sha256':sha(path)}

def audit():
    manifest=json.loads((ROOT/'release/audit.json').read_text())
    image=ROOT/'release'/manifest['candidate']
    golden_path=ROOT/'ihopebleepd-2IN13-Factory-Preserved.hex'
    assert sha(image)==manifest['candidate_sha256'],'Candidate does not match release audit'
    assert sha(golden_path)==manifest['baseline_sha256'],'Golden input mismatch'
    memory=read_hex(image);golden=read_hex(golden_path)
    expected=set(range(0,0x1d000))|set(range(0x1f000,FLASH_END))
    assert set(memory)==expected,'Unexpected HEX coverage'
    for start,end in PROTECTED_RANGES:assert not any(start<=a<end for a in memory),'Protected page included'
    assert all(memory[a]==golden[a] for a in range(0x1f000,FLASH_END)),'High code/CCFG differs from golden'
    end=int(manifest['extension_end'],16)
    assert EXTENSION_START<end<=EXTENSION_LIMIT
    section_addresses=set()
    for section in manifest['extension_sections']:
        start=int(section['start'],16)
        section_addresses.update(range(start,start+section['size']))
    assert len(section_addresses)==manifest['extension_bytes']
    assert min(section_addresses)==EXTENSION_START and max(section_addresses)+1==end
    assert all(memory[a]==golden[a]==0 for a in range(EXTENSION_START,end) if a not in section_addresses),'Nonzero alignment gap'
    assert all(golden[a]==0 for a in range(EXTENSION_START,EXTENSION_LIMIT)),'Unverified extension reservation'
    assert all(memory[a]==0 for a in range(end,EXTENSION_LIMIT)),'Tail contains unexpected data'
    round_end=(end+PAGE-1)//PAGE*PAGE
    extension_pages=(end-EXTENSION_START+PAGE-1)//PAGE
    caps_text=(ROOT/'firmware/inktag_compat.c').read_text(encoding='utf-8')
    match=re.search(r'put32\(out\+1,\s*(0x[0-9a-fA-F]+)u?\)',caps_text)
    assert match,'Capability field not found'
    mask=int(match[1],16)
    field_values={name:hex(word(memory,address)) for name,address in CCFG_FIELDS.items()}
    factory=(ROOT/'CC2640Backup.bin').read_bytes()
    assert hashlib.sha256(factory).hexdigest()==manifest['factory_backup_sha256']
    assert word(memory,0x1ffec)==0,'Unexpected current boot selector'
    hooked=[]
    for hook in manifest['hooks']:
        target=int(hook['target'],16)&~1
        hooked.append({'symbol':hook['symbol'],'site':hook['address'],'target':hex(target),'depends_on_mutable_extension':EXTENSION_START<=target<end})
    types_path=ROOT/'build/ota-research/webui/src/types.ts'
    ota_path=ROOT/'build/ota-research/webui/src/protocol/ota.ts'
    boards_path=ROOT/'upstream/ink-tag/webui/src/protocol/boards.ts'
    candidates=[types_path,ota_path,boards_path,ROOT/'upstream/ink-tag/webui/src/protocol/client.ts']
    types=types_path.read_text(encoding='utf-8') if types_path.exists() else ''
    types_match=re.search(r"\bota:\s*([^\n]+)",types)
    advertised_types=re.findall(r"'([^']+)'",types_match[1]) if types_match else []
    assert not(mask&0x20000),'Current image already advertises OTA; reassess'
    report={
        'audit_result':'PASS_READ_ONLY_ASSESSMENT',
        'ota_implementation_status':'NOT_IMPLEMENTED',
        'scope':'Current fixed-golden v0.1.5 architecture; not a proof that other CC2640 architectures cannot implement OTA',
        'candidate':image.relative_to(ROOT).as_posix(),'candidate_sha256':sha(image),
        'flash':{'bytes':FLASH_END,'page_bytes':PAGE,'mapped_hex_bytes':len(memory),
          'extension_start':hex(EXTENSION_START),'extension_limit_exclusive':hex(EXTENSION_LIMIT),
          'extension_bytes':end-EXTENSION_START,'extension_end_exclusive':hex(end),
          'remaining_tail_bytes':EXTENSION_LIMIT-end,'whole_unused_pages':[hex(a) for a in range(round_end,EXTENSION_LIMIT,PAGE)],
          'current_extension_pages':extension_pages,'second_equal_slot_bytes':extension_pages*PAGE,
          'second_equal_slot_fits_current_reservation':extension_pages*PAGE<=EXTENSION_LIMIT-round_end,
          'protected_ranges':['0x1d000..0x1dfff factory','0x1e000..0x1efff SNV'],
          'high_page_preserved':True},
        'boot':{'initial_sp':hex(word(memory,0)),'reset_vector':hex(word(memory,4)),
          'ccfg':field_values,'factory_image_valid_conf':hex(struct.unpack_from('<I',factory,0x1ffec)[0]),
          'current_uses_factory_bim_selector':word(memory,0x1ffec)==struct.unpack_from('<I',factory,0x1ffec)[0],
          'hooks':hooked,'recovery_path_independent_of_extension':'not provided by current image'},
        'webui':{'capability_mask':hex(mask),'ota_bit_set':bool(mask&0x20000),
          'upstream_ota_types':advertised_types,'cc2640_native_type_present':any('cc26' in s or s=='ti' for s in advertised_types),
          'board_identity':'cc2640r2_stellar_m3n','sources':[item for p in candidates if (item:=source(p))]},
        'external_flash':{'device_detected':None,'physical_presence':'UNKNOWN','model':None,'pins':None,
          'note':'No hardware probe performed. The separate Stellar reference board has commented-out external-flash wake/shutdown bodies; this neither proves presence nor absence on the user device.'},
        'conclusions':[
          'Do not advertise OTA merely by changing the capability bit.',
          'Current tail cannot hold a second equal-size extension image.',
          'Current hook targets are inside the update candidate and are not an independent recovery path.',
          'The old factory BIM selector differs from the current golden-based boot configuration; factory OAD compatibility is unproven.',
          'TI reference on-chip OAD can avoid external flash but requires a resident updater and a different fitting memory layout.',
          'Full-image off-chip OAD needs confirmed storage wiring and a boot/flash layout redesign; the TI last-page BIM layout collides with preserved high-page code and SNV here.',
          'A fixed golden base plus a resident extension updater is a candidate research direction, not yet a proven safe implementation.',
          'The fetched upstream OTA sources and pinned client have no native TI CC2640 adapter; a dedicated helper or a separately released upstream adapter is needed for a native supported path.'
        ],
        'writes_to_device':False,
        'hardware_validation':'NOT_TESTED'
    }
    return report

def main():
    parser=argparse.ArgumentParser(description='Read-only image and source assessment; never erases, writes or connects to a device.')
    parser.add_argument('--report',type=Path,help='Optional local JSON report output; does not modify a firmware image')
    args=parser.parse_args();report=audit()
    result=json.dumps(report,indent=2,ensure_ascii=False)+'\n'
    if args.report:
        args.report.parent.mkdir(parents=True,exist_ok=True);args.report.write_text(result,encoding='utf-8')
    print(result)

if __name__=='__main__':main()
