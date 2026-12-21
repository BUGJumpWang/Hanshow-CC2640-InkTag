from pathlib import Path
import hashlib, io, json, tempfile, zipfile
from firmware_emulation import Tag, ROOT, SCRATCH
from elftools.elf.elffile import ELFFile
from hex_image import read_hex

def archived(version):
    path=ROOT/'dist'/f'InkTag-CC2640-StellarM3N-v{version}-candidate.zip'
    if not path.exists():return None
    with zipfile.ZipFile(path) as z:
        audit=json.loads(z.read('release/audit.json'))
        elf=ELFFile(io.BytesIO(z.read('build/inktag-extension.out')))
        symbols={s.name:s['st_value'] for s in elf.get_section_by_name('.symtab').iter_symbols()}
        with tempfile.TemporaryDirectory() as directory:
            image=Path(directory)/'image.hex';image.write_bytes(z.read('release/'+audit['candidate']))
            assert hashlib.sha256(image.read_bytes()).hexdigest()==audit['candidate_sha256']
            memory=read_hex(image)
    return audit,memory,symbols

def stats(tag):
    tag.call(0x7413,[SCRATCH])
    return {'total':tag.read32(SCRATCH),'free':tag.read32(SCRATCH+4),'largest':tag.read32(SCRATCH+8)}

def registration(firmware=None,reserve=4560):
    t=Tag(golden_heap_reserve=reserve,firmware=firmware,bootstrap=False)
    return t,{'version':t.audit['version'],'image_sha256':t.audit['candidate_sha256'],'reserved_fixture_bytes':reserve,'ink_service_registered':len(t.registrations)==2,'state_present':bool(t.state),'heap_after_registration':stats(t)}

def main():
    history=[]
    for v in ('0.1.2','0.1.3'):
        firmware=archived(v)
        if firmware:
            t,result=registration(firmware);history.append(result)
            assert result['ink_service_registered']==(v=='0.1.2'),result
    t,result=registration()
    assert result['ink_service_registered'] and result['state_present'],result
    assert result['heap_after_registration']['free']>=200,result
    t.attrs,t.attr_count,t.callbacks=t.registrations[-1]
    t.read_cb=t.read32(t.callbacks);t.write_cb=t.read32(t.callbacks+4)
    t.configure_legacy_attributes();t.read_version(250);t.subscribe()
    before=stats(t)
    assert t.request(1)[0][2]==0
    assert not t.nfc_transactions and not t.pin_open_tables
    posts=len(t.posts);t.call('ink_nfc_irq',[0,13]);assert len(t.posts)==posts
    t.call(0xbc42,[25]);assert t.task_sleeps==[2500]
    assert stats(t)==before
    for opcode,payload in ((0x28,b''),(0x29,b''),(0x2a,b''),(0x2b,bytes.fromhex('010500d101015504')),(0x7d,b'')):
        assert t.request(opcode,payload)[0][2]==5,opcode
        assert stats(t)==before
        assert t.request(1)[0][2]==0
    assert not t.nfc_transactions and not t.nfc_eeprom_writes
    class FailNfcAllocation(Tag):
        def api(self,uc,address,size,user):
            if address==0x740e and self.arg(0)>728:
                self.ret(0);return
            super().api(uc,address,size,user)
    failed=FailNfcAllocation()
    assert failed.request(0x28)[0][2]==5 and failed.request(1)[0][2]==0
    assert len(failed.live_allocations)==2 and not failed.nfc_transactions
    healthy=Tag(golden_heap_reserve=2500)
    healthy_before=stats(healthy)
    assert healthy.request(0x28)[0][3:]==bytes.fromhex('0179001e1bc000080701')
    healthy_after=stats(healthy)
    assert healthy_after['free']>=1024 and healthy_after['free']<healthy_before['free']
    assert healthy.request(0x29)[0][4]==1 and stats(healthy)==healthy_after
    core=Tag();assert core.allocations[1][1]<=728
    assert core.request(0x28)[0][2]==0
    sizes={'startup_core_bytes':core.allocations[1][1],'optional_nfc_bytes':core.allocations[3][1],'healthy_golden_heap_before':healthy_before,'healthy_golden_heap_after':healthy_after}
    class RejectRegistration(Tag):
        def api(self,uc,address,size,user):
            if address==0x776e and self.arg(1)==0x160bd and self.arg(3)==6:
                self.ret(0x13);return
            super().api(uc,address,size,user)
    rejected=RejectRegistration(bootstrap=False)
    assert not rejected.state and len(rejected.live_allocations)==2
    report={'result':'PASS','candidate_sha256':t.audit['candidate_sha256'],'checks':[
        'Original golden heap manager machine code executes with real 0x200029c8..0x20003fff bounds; interrupt primitives only are stubbed',
        'With 4560 bytes reserved as a synthetic pre-existing load, legacy v0.1.2 registers and v0.1.3 silently omits InkTag when archived images are available',
        'Current InkTag service, version read, CCCD and HELLO succeed under the same constrained golden heap',
        'No startup or HELLO NFC allocation, pin acquisition or SPI traffic',
        'NFC reports BUSY under low memory, retains core service and leaks no memory; HELLO still works after every failure',
        'NFC allocation failure after heap check returns BUSY without null access or leaks; normal IRQ/delay paths tolerate unallocated NFC',
        'Optional NFC initializes once when the original heap has room and preserves at least 1024 free bytes in the tested fixture',
        'Failed GATT service registration preserves original anchor-clear behavior and retains attribute storage lifetime'],
        'memory':sizes,
        'current':result,'historical_comparison':history,'limitation':'4560-byte reservation is a controlled regression fixture, not a measurement of the device BLE heap. GATT registration/transport and RTOS scheduling are mocked; physical root cause remains to be confirmed.'}
    (ROOT/'release/ble-startup-report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
