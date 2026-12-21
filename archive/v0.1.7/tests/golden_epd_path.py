from pathlib import Path
import json, struct
from firmware_emulation import Tag
from unicorn import UC_HOOK_BLOCK
from unicorn.arm_const import UC_ARM_REG_SP
ROOT=Path(__file__).resolve().parents[1]
tag=Tag()
tag.raw_hardware=True
fixture=json.loads((ROOT/'build/frontend-image-fixture.json').read_text())
assert tag.request(8,bytes.fromhex(fixture['screen']))[0][2]==0
tag.monitor_stack=True
def monitor(uc,address,size,user):
    if tag.current_stack==0x20002080:tag.minimum_sp=min(tag.minimum_sp,uc.reg_read(UC_ARM_REG_SP))
token=tag.uc.hook_add(UC_HOOK_BLOCK,monitor)
try:
    assert tag.request(16,bytes.fromhex(fixture['begin']),transaction=33)[0][2]==0
    for chunk in fixture['chunks']:
        assert tag.request(17,bytes.fromhex(chunk),transaction=33)[0][2]==0
    assert bytes(tag.panel[0])==bytes.fromhex(fixture['black'])
    assert bytes(tag.panel[1])==bytes(v^255 for v in bytes.fromhex(fixture['red']))
    assert tag.request(18,transaction=33)==[bytes([18,33,0]),bytes([0xe2,0,0,18,33])]
    assert tag.gpio[20]==1 and tag.gpio[0]==1
    assert (0,0) in tag.gpio_history and tag.gpio[0]==1 and tag.gpio[1]==1 and tag.gpio[14]==1
    assert (1,0) not in tag.gpio_history and (14,0) not in tag.gpio_history
    assert tag.spi_commands[-3:]==[0x22,0x20,0x10]
    assert tag.request(9,b'\x03\x01')[0][2]==0
    assert bytes(tag.panel[0])==b'\xff'*2756 and bytes(tag.panel[1])==b'\0'*2756
    assert tag.request(6,struct.pack('<IhB',1795953600,480,0))[0][2]==0
    assert tag.request(9,b'\x02')[0][2]==0
    assert len(tag.panel[0])==2756 and len(tag.panel[1])==2756
    ndef=bytes.fromhex('d101bc5504')+b'x'*187
    tag.write32(0x40092008,tag.read32(0x40092008)+4)
    assert tag.request(0x2b,bytes.fromhex('01c000')+ndef)[0][2]==0
    commands=[bytes.fromhex(s) for s in ('00a4040007d276000085010100','00a4000c02e104','00b0000002','00b00002c0')]
    rf={'sent':len(tag.nfc_rf_sent),'block':0,'new':True,'reads':bytearray(),'reading':False}
    tag.nfc_registers[6]=0
    def during_epd_sleep(t):
        if len(t.nfc_rf_sent)>rf['sent']:
            last=t.nfc_rf_sent[-1];rf['sent']=len(t.nfc_rf_sent)
            if rf['reading']:rf['reads'].extend(last[1:])
            rf['block']=(last[0]&1)^1
            if last[0]&16:
                t.nfc_receive(bytes([0xa2|rf['block']]))
                return
        if commands:
            apdu=commands.pop(0);rf['reading']=not commands
            t.nfc_receive(bytes([2|rf['block']])+apdu,rf['new']);rf['new']=False
    tag.on_task_sleep=during_epd_sleep
    assert tag.request(9,bytes([2]))[0][2]==0
    tag.on_task_sleep=None
    if len(tag.nfc_rf_sent)>rf['sent'] and rf['reading']:rf['reads'].extend(tag.nfc_rf_sent[-1][1:])
    assert bytes(rf['reads'])==ndef+bytes.fromhex('9000'),bytes(rf['reads']).hex()
    assert tag.minimum_sp>=0x20001d50,hex(tag.minimum_sp)
finally:tag.uc.hook_del(token)
report={'result':'PASS','candidate_sha256':tag.audit['candidate_sha256'],'source':'ihope EPD driver machine code with audited RGB call hooks executes through GPIO/SPI boundaries',
 'checks':['BWR init/prepare/write/update/sleep sequence','real black/red RAM bytes from WebUI encoder',
           'WebUI clear writes white/empty accent','native clock passes through original LUT and driver',
           'NFC chained 192-byte read completes while original EPD refresh driver sleeps',
           'task stack stays within original 900-byte allocation'],
 'epd_stack_bottom':hex(0x20001d50),'measured_minimum_sp':hex(tag.minimum_sp),
 'observed_stack_headroom_bytes':tag.minimum_sp-0x20001d50,
 'limitation':'PIN/SPI hardware, delays, busy GPIO, heap and BLE ICall dispatch are mocked; RTOS preemption and radio are not executed'}
(ROOT/'release/golden-epd-report.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
