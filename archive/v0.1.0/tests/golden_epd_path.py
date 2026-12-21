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
    assert tag.spi_commands[-3:]==[0x22,0x20,0x10]
    assert tag.request(9,b'\x03\x01')[0][2]==0
    assert bytes(tag.panel[0])==b'\xff'*2756 and bytes(tag.panel[1])==b'\0'*2756
    assert tag.request(6,struct.pack('<IhB',1795953600,480,0))[0][2]==0
    assert tag.request(9,b'\x02')[0][2]==0
    assert len(tag.panel[0])==2756 and len(tag.panel[1])==2756
    assert tag.minimum_sp>=0x20001d50,hex(tag.minimum_sp)
finally:tag.uc.hook_del(token)
report={'result':'PASS','source':'Unmodified ihope EPD driver machine code executes through GPIO/SPI boundaries',
 'checks':['BWR init/prepare/write/update/sleep sequence','real black/red RAM bytes from WebUI encoder',
           'WebUI clear writes white/empty accent','native clock passes through original LUT and driver',
           'task stack stays within original 900-byte allocation'],
 'epd_stack_bottom':hex(0x20001d50),'measured_minimum_sp':hex(tag.minimum_sp),
 'observed_stack_headroom_bytes':tag.minimum_sp-0x20001d50,
 'limitation':'PIN/SPI hardware, delays, busy GPIO, heap and BLE ICall dispatch are mocked; RTOS preemption and radio are not executed'}
(ROOT/'release/golden-epd-report.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
