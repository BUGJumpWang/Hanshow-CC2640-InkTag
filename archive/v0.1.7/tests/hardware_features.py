from pathlib import Path
import json, struct
from firmware_emulation import Tag, SCRATCH
from unicorn import UC_HOOK_BLOCK
from unicorn.arm_const import UC_ARM_REG_SP
ROOT=Path(__file__).resolve().parents[1]
def levels(mask):return {1:0 if mask&1 else 1,14:0 if mask&2 else 1,0:0 if mask&4 else 1}
def assert_led(tag,mask):
    assert {p:tag.gpio[p] for p in (0,1,14)}==levels(mask),tag.gpio
def main():
    tag=Tag();checks=[]
    assert tag.factory_calls==[bytes.fromhex('e454e832daa4')]
    assert tag.gap_name==b'InkTag_54E4'
    assert tag.scan_response==bytes([12,9])+tag.gap_name+bytes.fromhex('051210001000020ac4')
    other=Tag(bytes.fromhex('112233445566'))
    assert other.gap_name==b'InkTag_2211'
    assert other.request(3)[0][8:14]==bytes.fromhex('665544332211')
    for invalid in (bytes(6),b'\xff'*6):
        absent=Tag(invalid);assert not absent.factory_calls
    checks.append('per-device factory address, big-endian suffix, scan/GATT/identity name agreement; no fixed cloned MAC; invalid FCFG never passed to HCI')
    original=[0x00062009,0x80c00014,0x80c00000,0x80c0000b,0x80c0000a,0x80c0000c,0xfe]
    tag.uc.mem_write(SCRATCH,struct.pack('<7I',*original))
    assert tag.call('ink_pin_open',[0x200007a8,SCRATCH])==0x200007a8
    assert tag.pin_open_tables[-1]==original[:-1]+[0x80c00001,0x80c0000e,0xfe]
    tag.write32(0x200007a0,0)
    tag.gpio_history.clear();tag.call('ink_dispatch',[0]);assert not any(p in (0,1,14) for p,v in tag.gpio_history)
    tag.write32(0x200007a0,0x200007a8)
    checks.append('original EPD PIN ownership/settings preserved; red/green added outputs HIGH at open; GPIO writes skipped before PIN handle exists')
    assert tag.request(0x24)[0][3:]==b'\x01\x01'
    identity=tag.request(3)[0]
    tag.read_version(len(identity)+2);assert tag.request(3)[0][2]==0
    tag.read_version(len(identity)+1);assert tag.request(3)[0][2]==2
    tag.read_version(250)
    assert tag.request(0x70)[0][3:]==bytes([1,3,1,2,5])
    for mask in range(8):
        assert tag.request(0x71,bytes([1,mask]))[0][2]==0;assert_led(tag,mask)
    assert tag.request(0x71,bytes([1,8]))[0][2]==3
    tag.write32(0x40092008,2);tag.call('ink_dispatch',[0]);assert_led(tag,0)
    assert tag.request(0x71,b'\x02')[0][2]==0;assert_led(tag,1)
    for now,mask in ((3,2),(4,4),(5,0)):
        tag.write32(0x40092008,now);tag.call('ink_dispatch',[0]);assert_led(tag,mask)
    checks.append('active-low RGB masks 0..7 and red/green/blue scan; invalid mask rejected; tests automatically turn off')
    tag.call('ink_refresh_led',[0,0]);assert_led(tag,4)
    assert tag.request(0x25,b'\x01\x00')[0][2]==0;assert_led(tag,0)
    tag.call('ink_refresh_led',[0,1]);assert_led(tag,0)
    tag.call('ink_refresh_led',[0,0]);assert_led(tag,0)
    assert tag.request(0x25,b'\x01\x03')[0][2]==0;assert_led(tag,0)
    assert tag.request(0x25,b'\x01\x02')[0][2]==3
    assert tag.request(0x25,b'\x01\x01')[0][2]==0;assert_led(tag,4)
    tag.call('ink_refresh_led',[0,1]);assert_led(tag,0)
    checks.append('WebUI off/all/critical policies; blue refresh indicator replaces original DIO0 write; off/critical suppress normal refresh')
    assert tag.request(0x71,b'\x05\x01')[0][2]==0
    tag.call('ink_event_pend',[0x200009dc,0,1,0xffffffff]);assert tag.wait_timeout==100000
    tag.write32(0x40092008,6);tag.call('ink_dispatch',[0]);assert_led(tag,4)
    tag.write32(0x40092008,7);tag.call('ink_dispatch',[0]);assert_led(tag,0)
    tag.write32(0x40092008,35);tag.call('ink_dispatch',[0]);assert_led(tag,0)
    tag.call('ink_event_pend',[0x200009dc,0,1,0xffffffff]);assert tag.wait_timeout==0xffffffff
    assert tag.request(0x71,b'\x05\x01')[0][2]==0
    assert tag.request(0x71,b'\x05\x00')[0][2]==0;assert_led(tag,0)
    assert tag.request(0x71,b'\x05\x01')[0][2]==0
    tag.subscribe(2);tag.call('ink_dispatch',[2]);assert_led(tag,0)
    checks.append('locate blinking/stop/30-second bound/reconnect cancellation; no periodic wake after test ends')
    nfc=Tag();nfc_minimum_sp=[0xffffffff]
    def monitor_nfc(uc,address,size,user):
        if nfc.current_stack==0x20002080:nfc_minimum_sp[0]=min(nfc_minimum_sp[0],uc.reg_read(UC_ARM_REG_SP))
    token=nfc.uc.hook_add(UC_HOOK_BLOCK,monitor_nfc)
    assert nfc.request(0x28)[0][3:]==bytes.fromhex('0179001e1bc000080701')
    assert nfc.request(0x29)[0][12:19]==bytes.fromhex('05112233445566')
    nfc.uc.hook_del(token)
    assert nfc_minimum_sp[0]>=0x20001d50,hex(nfc_minimum_sp[0])
    assert nfc.pin_open_tables[-1]==[0xa0c00004,0xa0800005,0xa0800006,0x80002010,0x8000200d,0xfe]
    assert nfc.gpio[4]==1 and nfc.gpio[6]==0 and nfc.gpio[5]==0
    assert not nfc.nfc_eeprom_writes
    assert nfc.request(0x28,b'x')[0][2]==3 and nfc.request(0x29,b'x')[0][2]==3
    checks.append('real BCC-checked UID over mode-1 SPI; independent PIN ownership; queries do not program EEPROM; full RF/NDEF checks in nfc-type4-report')
    orientation=Tag()
    assert orientation.request(7)[0][7]==11
    assert orientation.request(6,struct.pack('<IhB',1795953600,480,0))[0][2]==0
    assert orientation.request(9,b'\x02')[0][2]==0
    corrected=bytes(orientation.panel[0])
    assert orientation.request(8,orientation.screen(transform=3))[0][2]==0
    assert orientation.request(9,b'\x02')[0][2]==0
    previous=bytes(orientation.panel[0])
    assert corrected==b''.join(previous[row*13:(row+1)*13] for row in reversed(range(212)))
    assert corrected!=previous
    checks.append('default transform 11 native clock is exact logical X reflection of previous transform 3, preserving other axis')
    report={'result':'PASS','candidate_sha256':tag.audit['candidate_sha256'],'checks':checks,
      'nfc_epd_stack_minimum_sp':hex(nfc_minimum_sp[0]),'nfc_epd_stack_observed_headroom_bytes':nfc_minimum_sp[0]-0x20001d50,
      'limitation':'NFC SPI/UID model and RGB GPIO assertions execute compiled firmware; actual power, NFC RF, timing and physical LEDs remain unverified.'}
    (ROOT/'release/hardware-features-report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
if __name__=='__main__':main()
