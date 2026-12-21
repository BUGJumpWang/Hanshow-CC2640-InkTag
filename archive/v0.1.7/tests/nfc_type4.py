from pathlib import Path
import json, struct, zlib
from firmware_emulation import Tag
from unicorn import UC_HOOK_BLOCK
from unicorn.arm_const import UC_ARM_REG_SP
ROOT=Path(__file__).resolve().parents[1]
def uri(suffix):
    suffix=suffix.encode() if isinstance(suffix,str) else suffix
    return b'\xd1\x01'+bytes([len(suffix)+1])+b'U\x04'+suffix

def set_ndef(t,data):
    t.write32(0x40092008,t.read32(0x40092008)+11)
    return t.request(0x2b,b'\x01'+struct.pack('<H',len(data))+data)[0][2]

def command(op,sequence=0,payload=b'',corrupt=False):
    prefix=f'IKNC1:{sequence:08X}:{op:02X}:{payload.hex().upper()}:'.encode()
    checksum=(zlib.crc32(prefix)^int(corrupt))&0xffffffff
    text=prefix+f'{checksum:08X}'.encode()
    return b'\xd1\x01'+bytes([len(text)+3])+b'T\x02en'+text

class Reader:
    def __init__(self,t,fsdi=2):
        self.t=t;self.block=0;self.new=True;t.nfc_registers[6]=fsdi<<4
        self.max_frame=(16,24,32)[min(fsdi,2)]-2
    def wire(self,frame):
        t=self.t;before=len(t.nfc_rf_sent)
        t.nfc_receive(frame,self.new);self.new=False
        posts=len(t.posts)
        t.call(t.nfc_callback,[t.nfc_pin_handle,13])
        assert len(t.posts)==posts+1 and t.posts[-1][1]==2
        t.call('ink_dispatch',[2])
        frames=t.nfc_rf_sent[before:]
        assert len(frames)==1,(frame,frames)
        assert len(frames[0])<=self.max_frame
        return frames[0]
    def apdu(self,data):
        parts=[data[i:i+29] for i in range(0,len(data),29)]
        for i,part in enumerate(parts):
            more=i<len(parts)-1
            frame=self.wire(bytes([2|self.block|(16 if more else 0)])+part)
            if more:
                self.block^=1;assert frame==bytes([0xa2|self.block])
        out=bytearray()
        while True:
            assert frame[0]&0xe6==2,frame
            out.extend(frame[1:]);self.block=(frame[0]&1)^1
            if not frame[0]&16:break
            frame=self.wire(bytes([0xa2|self.block]))
        return bytes(out)
    def select(self,file=4):
        assert self.apdu(bytes.fromhex('00a4040007d276000085010100'))==b'\x90\x00'
        assert self.apdu(bytes.fromhex('00a4000c02e1')+bytes([file]))==b'\x90\x00'
    def read(self,n,offset=0):
        return self.apdu(b'\x00\xb0'+struct.pack('>H',offset)+bytes([n]))
    def update(self,offset,data):
        return self.apdu(b'\x00\xd6'+struct.pack('>H',offset)+bytes([len(data)])+data)

def main():
    t=Tag();checks=[];minimum=[0xffffffff]
    def monitor(uc,address,size,user):
        if t.current_stack==0x20002080:minimum[0]=min(minimum[0],uc.reg_read(UC_ARM_REG_SP))
    hook=t.uc.hook_add(UC_HOOK_BLOCK,monitor)
    original=bytes(t.nfc_eeprom)
    assert t.request(0x28)[0][3:]==bytes.fromhex('0179001e1bc000080701')
    snapshot=t.request(0x7d)[0][3:]
    assert len(snapshot)==51 and snapshot[0:4]==bytes([1,0,0,0x2b])
    assert t.request(0x2a)[0][6:]==uri('solar2ain.github.io/ink-tag/')
    assert not t.nfc_eeprom_writes
    for bad in (b'\xd1',b'Q\x01\x01U\x04',b'\xd1\x01\xffU\x04',b'\xd1\x01\x01U\x04extra'):
        assert set_ndef(t,bad)==3
    assert not t.nfc_eeprom_writes
    data=uri('example.org/stella')
    assert set_ndef(t,data)==0
    changed={i for i in range(1024) if t.nfc_eeprom[i]!=original[i]}
    allowed=set(range(0x3a0,0x3a4))|set(range(0x3b0,0x3b8))
    assert changed<=allowed and changed
    assert t.nfc_registers[14]==0x2b and t.nfc_eeprom[0x390:0x3a0]==original[0x390:0x3a0]
    assert t.nfc_eeprom[0x3b3]==original[0x3b3] and t.nfc_eeprom[0x3b7]==original[0x3b7]
    assert t.task_sleeps==[1500]*3
    assert t.nfc_pin_irq==0x8005000d and t.nfc_callback
    count=len(t.nfc_eeprom_writes)
    assert set_ndef(t,data)==0 and len(t.nfc_eeprom_writes)==count
    checks.append('explicit valid SET_NFC_NDEF alone provisions three RF pages; verified waits, readback and no repeated programming; all 1012 other EEPROM bytes and regulator preserved')
    r=Reader(t);r.select(3)
    assert r.read(15)==bytes.fromhex('000f2000c000c00406e10400c20000')+b'\x90\x00'
    assert r.apdu(bytes.fromhex('00a4000c02e104'))==b'\x90\x00'
    assert r.read(2)==struct.pack('>H',len(data))+b'\x90\x00'
    assert r.read(len(data),2)==data+b'\x90\x00'
    assert r.read(1,200)==b'k\x00'
    assert r.apdu(bytes.fromhex('80b0000002'))==b'n\x00'
    assert r.apdu(bytes.fromhex('00ff0000'))==b'm\x00'
    assert r.apdu(bytes.fromhex('00b00000'))==b'g\x00'
    checks.append('ISO7816 Type4 NDEF AID/CC/NDEF selects, CC TLV, READ BINARY/NLEN, invalid CLA/INS/offset/length status words')
    large=uri(b'x'*187);assert len(large)==192 and set_ndef(t,large)==0
    r=Reader(t,0);r.select()
    assert r.read(192,2)==large+b'\x90\x00'
    assert t.request(0x2a)[0][3:]==b'\x01\xc0\x00'+large
    t.read_version(100);assert t.request(0x2a)[0][2]==2;t.read_version(250)
    checks.append('192-byte BLE NDEF response and negotiated reader FSDI=0; ISO-DEP response chaining stays within 16-byte RF frames including CRC')
    r=Reader(t);r.select()
    assert r.update(0,b'\x00\x00')==b'\x90\x00'
    assert r.read(2)==b'\x00\x00\x90\x00'
    assert r.update(2,large[:60])==b'\x90\x00'
    assert r.update(0,b'\x00\xc0')==b'i\x85'
    assert r.update(62,large[60:])==b'\x90\x00'
    assert r.update(0,b'\x00\xc0')==b'\x90\x00'
    assert r.read(192,2)==large+b'\x90\x00'
    assert r.update(194,b'x')==b'k\x00'
    assert r.apdu(bytes.fromhex('00a4000c02e103'))==b'\x90\x00'
    assert r.update(0,b'\x00\x00')==b'i\x86'
    checks.append('phone-style UPDATE BINARY with zero NLEN, I-block command chaining, coverage-checked atomic commit, CC write denial and bounds')
    assert set_ndef(t,data)==0
    r=Reader(t);r.select()
    initial=bytes([2|r.block])+bytes.fromhex('00b0000002')
    first=r.wire(initial);assert r.wire(initial)==first
    assert r.wire(bytes([0xb2|(first[0]&1)]))==first
    r.block=(first[0]&1)^1
    assert r.read(len(data),2)==data+b'\x90\x00'
    assert r.wire(b'\xc2')==b'\xc2'
    checks.append('duplicate I-block and R-NACK replay; deselect response; no duplicated APDU side effects')
    for op in (1,2,3,4,8,9,11,12):
        payload=struct.pack('<I',1795953600) if op==12 else b''
        assert set_ndef(t,command(op,op,payload))==0
        r=Reader(t);r.select();r.read(len(command(op,op,payload)),2)
        status=t.request(0x29)[0][3:]
        assert status[2]==2 and status[3]==op and int.from_bytes(status[4:8],'little')==op,(op,status)
        if op==12:assert int.from_bytes(t.request(5)[0][3:7],'little')==1795953600
    checks.append('IKNC1 CRC and little-endian SET_TIME; PING/info/calendar/clock/pause/BLE-transfer/clear execute from queued EPD work only')
    for content,result in ((command(1,12),5),(command(1,13,corrupt=True),4),(command(5,13),6)):
        assert set_ndef(t,content)==0;r=Reader(t);r.select();r.read(len(content),2)
        assert t.request(0x29)[0][5]==result
    reusable=command(1,0);assert set_ndef(t,reusable)==0;r=Reader(t);r.select();r.read(len(reusable),2)
    start=t.read32(0x40092008);t.write32(0x40092008,start+1);r.read(len(reusable),2)
    t.write32(0x40092008,start+2);t.call('ink_dispatch',[0])
    assert t.request(0x29)[0][5]==2 and t.gpio[14]==1
    r=Reader(t);r.select();r.read(len(reusable),2);assert t.gpio[14]==0
    checks.append('stale nonzero sequences, CRC failure and unsupported slot command rejected; reusable sequence consumed once per RF activation')
    before=len(t.nfc_transactions);t.nfc_receiving=True;t.nfc_registers[7]=0x28;t.nfc_update_irq()
    t.call('ink_dispatch',[0]);t.request(0x28);t.request(0x29);t.request(0x7d)
    assert len(t.nfc_transactions)==before
    t.nfc_receiving=False;t.nfc_registers[7]=0;t.nfc_update_irq()
    checks.append('masked RxStart plus latched TxDone never causes SPI access during contactless reception; cached capabilities/status/snapshot are safe while RF RX is in progress')
    t.write32(0x40092008,t.read32(0x40092008)+11);t.call('ink_dispatch',[0])
    sent=len(t.nfc_rf_sent)
    def inject(tag):
        if len(tag.nfc_rf_sent)==sent and tag.nfc_irq:
            tag.nfc_receive(bytes.fromhex('0200a4040007d276000085010100'),True)
            tag.on_task_sleep=None
    t.on_task_sleep=inject;t.task_sleeps.clear();t.call(0xbc42,[100])
    assert len(t.nfc_rf_sent)==sent+1 and t.nfc_rf_sent[-1]==b'\x02\x90\x00'
    assert sum(t.task_sleeps)==10500 and max(t.task_sleeps)<=1000
    checks.append('compiled original delay entry tail-branches to NFC-aware Task_sleep slices; RF APDU serviced during a 100-ms EPD wait, preserving requested EPD sleep ticks plus a 5-ms RF transmit guard')
    t.uc.hook_del(hook)
    assert minimum[0]>=0x20001d50,hex(minimum[0])
    t.call('ink_event_pend',[0x200009dc,0,1,0xffffffff]);assert t.wait_timeout==0xffffffff
    t.request(0x71,b'\x01\x00');t.request(0x25,b'\x01\x00');t.request(10,b'\x06')
    t.call('ink_event_pend',[0x200009dc,0,1,0xffffffff]);assert t.wait_timeout==0xffffffff
    t.nfc_receive(bytes.fromhex('1200a40400'),True);t.call('ink_dispatch',[2])
    t.call('ink_event_pend',[0x200009dc,0,1,0xffffffff]);assert t.wait_timeout==1000000
    at=t.read32(0x40092008);t.write32(0x40092008,at+5)
    t.call('ink_event_pend',[0x200009dc,0,1,0xffffffff]);assert t.wait_timeout==500000
    t.write32(0x40092008,at+10)
    t.call('ink_event_pend',[0x200009dc,0,1,0xffffffff]);assert t.wait_timeout==1
    t.call('ink_dispatch',[0]);t.call('ink_event_pend',[0x200009dc,0,1,0xffffffff]);assert t.wait_timeout==0xffffffff
    checks.append('Completed RF response cache adds no polling wake; incomplete command chaining schedules one exact 10-second cleanup deadline and returns to indefinite idle; NFC path fits original EPD stack')
    for bad in (bytes(9),b'\xff'*9,bytes.fromhex('051122bf3344556644'),bytes.fromhex('051122be3344556645')):
        bad_tag=Tag();bad_tag.nfc_eeprom[:9]=bad
        assert bad_tag.request(0x28)[0][3:]==bytes([1])+bytes(8)+bytes([1])
        assert bad_tag.request(0x29)[0][3:]==bytes([1])+bytes(19)
    for bad_tag in (Tag(nfc_connected=False),Tag(nfc_pins_available=False)):
        assert bad_tag.request(0x28)[0][4:6]==b'\x00\x00'
        assert not bad_tag.nfc_eeprom_writes
    bad_tag=Tag();bad_tag.nfc_registers[14]=255;assert bad_tag.request(0x29)[0][4]==0
    replacement=Tag();replacement.nfc_eeprom[:9]=bytes.fromhex('043254ea7698ba5501')
    assert replacement.request(0x29)[0][12:19]==bytes.fromhex('0432547698ba55')
    class UnstableTag(Tag):
        def nfc_gpio(self,pin,value):
            super().nfc_gpio(pin,value)
            if pin==4 and value and len(self.nfc_transactions)==1:
                self.nfc_eeprom[0]^=1;self.nfc_eeprom[3]^=1
    assert UnstableTag().request(0x29)[0][4]==0
    missing=Tag(nfc_connected=False);assert missing.request(0x29)[0][4]==0
    missing.nfc_connected=True;assert missing.request(0x29)[0][4]==1
    missing.nfc_connected=False;assert missing.request(0x29)[0][3:]==bytes([1])+bytes(19)
    failed=Tag();failed.nfc_write_fail=True
    assert set_ndef(failed,data)==8 and not failed.nfc_eeprom_writes and not failed.nfc_callback
    checks.append('bad UID/BCC/missing pins/absent device/regulator-FF never claim presence; EEPROM failure returns IO_ERROR and does not arm RF')
    restored=Tag();old=bytes(restored.nfc_eeprom);snap=restored.request(0x7d)[0][3:]
    assert set_ndef(restored,data)==0
    assert restored.request(0x7d,b'RFv1'+b'\x00'*7+snap[11:23])[0][2]==3
    assert restored.request(0x7d,b'RFv1'+snap[4:11]+snap[11:23])[0][2]==0
    assert bytes(restored.nfc_eeprom)==old
    boot2=Tag();assert set_ndef(boot2,data)==0
    reboot=Tag();reboot.nfc_eeprom[:]=boot2.nfc_eeprom
    assert reboot.request(0x7d)[0][4]==1
    assert reboot.request(0x7d,b'RFv1'+snap[4:11]+snap[11:23])[0][2]==0
    assert reboot.request(0x7d)[0][4]==0 and bytes(reboot.nfc_eeprom)==old
    wrap=Tag()
    for sequence,result in ((0xfffffffe,2),(1,2),(0xfffffffd,5)):
        text=command(1,sequence);assert set_ndef(wrap,text)==0
        reader=Reader(wrap);reader.select();reader.read(len(text),2)
        assert wrap.request(0x29)[0][5]==result
    checks.append('cross-MCU-reset snapshot restore does not re-arm a restored non-Type4 mode; sequence wrap uses signed modular comparison')
    checks.append('maintenance snapshot and UID-bound RF-only restore round-trip all EEPROM bytes; wrong-device snapshot rejected')
    report={'result':'PASS','candidate_sha256':t.audit['candidate_sha256'],'checks':checks,
        'epd_stack_minimum_sp':hex(minimum[0]),'observed_stack_headroom_bytes':minimum[0]-0x20001d50,
        'peak_fixture_heap_bytes':t.peak_heap_bytes,
        'limitation':'Compiled Cortex-M3 firmware executes against a mode-1 GPIO/SPI/FIFO/register/EEPROM model; real power, RF analogue frontend, bus timing, phone interoperability and RTOS preemption remain untested.'}
    (ROOT/'release/nfc-type4-report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
if __name__=='__main__':main()
