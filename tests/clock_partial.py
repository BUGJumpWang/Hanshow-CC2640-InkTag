from pathlib import Path
import datetime,hashlib,json,re,struct,time
from functools import lru_cache
from firmware_emulation import Tag,ROOT
from unicorn import UC_HOOK_BLOCK
from unicorn.arm_const import UC_ARM_REG_SP

BASELINE,FAULT,LAST_PARTIAL,LOW_VOLTAGE=1,2,4,8

def stamp(text):
    return int(datetime.datetime.fromisoformat(text).replace(tzinfo=datetime.timezone(datetime.timedelta(hours=8))).timestamp())

def sync(t,text):
    assert t.request(6,struct.pack('<IhB',stamp(text),480,1))[0][2]==0

def state(t):
    p=t.request(0x7c)[0]
    assert p[2]==0 and len(p)==9 and p[3]==1
    return {'enabled':p[4],'limit':p[5],'count':p[6],'flags':p[7],'busy_delay_budget_seconds':p[8]}

def configure(t,enabled=1,limit=1):
    assert t.request(0x7c,bytes([1,enabled,limit]))[0][2]==0

class TraceTag(Tag):
    def __init__(self):
        self.tracing=False;self.packets=[];self.activations=[];self.fault_stage=None;self.busy_reads=0
        super().__init__();self.raw_hardware=True;self.tracing=True
    def reset_trace(self):
        self.packets.clear();self.activations.clear();self.busy_reads=0
    def api(self,uc,address,size,user):
        if self.tracing and address==0x9226 and self.arg(0)==9:
            self.busy_reads+=1
            busy=(self.fault_stage=='initial' or
                  self.fault_stage=='reset' and any(c==0x12 for c,d in self.packets) or
                  self.fault_stage=='update' and 0xc7 in self.activations or
                  self.fault_stage=='shutdown' and 0xc3 in self.activations)
            self.ret(int(bool(busy)));return
        if self.tracing and address==0xbc54:
            value=self.arg(0)&255
            if not self.gpio.get(11,1):
                if value==0x20:
                    values=[bytes(d) for c,d in self.packets if c==0x22]
                    if values:self.activations.append(values[-1][0])
                self.packets.append([value,bytearray()])
            else:
                assert self.packets,'SPI data without a command'
                self.packets[-1][1].append(value)
            self.ret();return
        return super().api(uc,address,size,user)

def values(t,command):return [bytes(d) for c,d in t.packets if c==command]
def planes(t):
    return tuple(values(t,c)[-1] for c in (0x24,0x26))
def tick(t,rtc):
    t.reset_trace();t.write32(0x40092008,rtc);t.call('ink_dispatch',[0])
def baseline(t):
    t.reset_trace();assert t.request(9,bytes([2]))[0][2]==0
def full(t):
    assert values(t,0x22)==[bytes([0xb1]),bytes([0xc7]),bytes([0xc3])]
    assert not values(t,0x32) and all(len(p)==2756 for p in planes(t))
    b,r=planes(t);assert all((x&y)==y for x,y in zip(b,r))
    assert t.gpio[20]==1 and not t.read8(0x200009d2)
    assert state(t)['flags']==BASELINE and state(t)['count']==0
    return planes(t)

@lru_cache(maxsize=24)
def reference(text):
    t=Tag();sync(t,text);assert t.request(9,bytes([2]))[0][2]==0
    return tuple(bytes(t.panel[p]) for p in (0,1))

def clock_mask(black):
    out=bytearray([255]*2756)
    for x in range(58,158):
        for y in range(31,74):
            i=x*13+y//8;bit=128>>(y&7)
            if not black[i]&bit:out[i]&=255^bit
    return bytes(out)

def halo_old_mask(old_mask,new_mask):
    points=lambda mask:{(x,y) for x in range(58,158) for y in range(31,74)
                        if not(mask[x*13+y//8]&(128>>(y&7)))}
    old_points,new_points=points(old_mask),points(new_mask)
    erased=old_points-new_points
    neighbors={(x+dx,y+dy) for x,y in erased for dx in (-1,0,1) for dy in (-1,0,1)}
    extra=neighbors-(old_points|new_points)
    assert all(57<=x<159 and 30<=y<75 for x,y in extra)
    out=bytearray(old_mask)
    for x,y in extra:out[x*13+y//8]&=255^(128>>(y&7))
    return bytes(out),extra

def check_partial(t,old,new,lut):
    assert values(t,0x32)==[lut]
    assert values(t,0x01)==[bytes.fromhex('d30000')]
    assert values(t,0x44)==[bytes([0,12])] and values(t,0x45)==[bytes.fromhex('d3000000')]
    assert values(t,0x2c)==[bytes([0x5a])] and values(t,0x3c)==[bytes([0])]
    assert values(t,0x03)==[bytes([0x15])] and values(t,0x04)==[bytes.fromhex('41a832')]
    assert values(t,0x3a)==[bytes([0x30])] and values(t,0x3b)==[bytes([10])]
    assert values(t,0x22)==[bytes([0xc7]),bytes([0xc3])] and values(t,0x10)==[bytes([1])]
    assert not any(c in (0x18,0x37,0x2f,0x30) for c,d in t.packets)
    new_mask,old_mask=planes(t)
    logical_old,logical_new=clock_mask(old[0]),clock_mask(new[0])
    expected_old,extra=halo_old_mask(logical_old,logical_new)
    assert new_mask==logical_new and old_mask==expected_old
    assert old[1]==new[1]
    for x,y in extra:
        i=x*13+y//8;bit=128>>(y&7)
        assert logical_old[i]&bit and new_mask[i]&bit, "Halo overlaps old or target black"
        assert not(old[1][i]&bit), "Halo overlaps visible red"
    result=bytearray(old[0]);draw=erase=0
    for i,(before,after) in enumerate(zip(old_mask,new_mask)):
        assert ((before^after)&old[1][i])==0,'Changed bit overlaps visible red'
        drawn=before&(after^255);erased=(before^255)&after
        draw+=bin(drawn).count('1');erase+=bin(erased).count('1')
        result[i]=(result[i]&(~drawn&255))|erased
    assert bytes(result)==new[0], 'Nominal LUT masks fail to erase/draw exact compiled time'
    assert 0<draw+erase<22048
    assert t.gpio[20]==1 and t.gpio[10]==1 and not t.read8(0x200009d2)
    assert state(t)['flags']==BASELINE|LAST_PARTIAL
    logical_erase=sum(bin((before^255)&after).count('1') for before,after in zip(logical_old,logical_new))
    assert erase==logical_erase+len(extra)
    if not logical_erase:assert not extra
    return {'nominal_draw_bits':draw,'nominal_erase_bits':erase,'logical_erase_bits':logical_erase,'forced_white_halo_bits':len(extra),'old_ram_bytes':len(old_mask),'new_ram_bytes':len(new_mask)}

def main():
    start=time.monotonic();checks=[];cases=[]
    source=ROOT/'upstream/waveshare-partial/EPD_2in13_V2.c'
    provenance=json.loads(source.with_name('SOURCE.json').read_text())
    assert hashlib.sha256(source.read_bytes()).hexdigest()==provenance['sha256']
    text=source.read_text();array=text.split('const unsigned char EPD_2IN13_V2_lut_partial_update[]= {',1)[1].split('};',1)[0]
    array=re.sub(r'//[^\n]*','',array)
    lut=bytes(int(v,16) for v in re.findall(r'0x([0-9a-fA-F]+)',array))[:70]
    legacy_lut=lut
    from hex_image import read_hex
    golden=read_hex(ROOT/'ihopebleepd-2IN13-Factory-Preserved.hex')
    original=bytes(golden[0x1459c+i] for i in range(70))
    previous_lut=bytearray(bytes(7)+original[7:14]+original[:7]+bytes(14)+original[35:])
    previous_lut[46]=12;previous_lut=bytes(previous_lut)
    assert hashlib.sha256(previous_lut).hexdigest()=="2c307b1978523bd690215a7fd067011fdef90e2320426f4527c55cabf9b61c5f"
    lut=bytearray(previous_lut);lut[36]=6;lut[46]=15;lut=bytes(lut)
    assert [i for i in range(70) if lut[i]!=previous_lut[i]]==[36,46]
    assert previous_lut[36]==3 and lut[36]==6 and previous_lut[46]==12 and lut[46]==15
    assert (lut[7]>>4)&3==1 and (lut[14]>>4)&3==0
    assert (lut[9]>>4)&3==2 and (lut[16]>>4)&3==0
    def nominal_code_units(table,row,code):
        return sum(table[35+group*5+phase]*(table[39+group*5]+1)
                   for group in range(7) for phase in range(4)
                   if (table[row+group]>>(6-2*phase))&3==code)
    erase_before={name:nominal_code_units(previous_lut,7,code) for name,code in (("VSH1",1),("VSL",2))}
    erase_after={name:nominal_code_units(lut,7,code) for name,code in (("VSH1",1),("VSL",2))}
    assert erase_before=={"VSH1":36,"VSL":63} and erase_after=={"VSH1":45,"VSL":72}
    assert erase_after["VSH1"]-erase_before["VSH1"]==erase_after["VSL"]-erase_before["VSL"]==9
    assert erase_after["VSH1"]-erase_after["VSL"]==erase_before["VSH1"]-erase_before["VSL"]
    assert all(nominal_code_units(lut,14,code)==nominal_code_units(previous_lut,14,code) for code in (1,2,3))
    for group in range(7):
        for phase in range(4):
            if (lut[14+group]>>(6-2*phase))&3:
                index=35+group*5+phase
                assert lut[index]==previous_lut[index],"Active write-black phase changed"
    assert len(lut)==70 and lut!=legacy_lut
    assert lut[:7]==bytes(7) and lut[21:35]==bytes(14)
    assert lut[7:14]==bytes.fromhex('10602000000000') and lut[14:21]==bytes.fromhex('80604000000000')
    assert lut[35:50]==bytes([3,6,0,0,2,9,9,0,0,2,9,15,0,0,2]) and not any(lut[50:])
    checks.append('Waveform revision 4 differs from v0.1.8 only at LUT indices 36 and 46: TP[0B] 3 to 6 and TP[2B] 12 to 15 add equal nominal erase-row VSH1/VSL duration units; active write-black timings, source codes and analog settings remain unchanged; nominal duration difference is NOT proof of charge balance or optical cleanup, and VSS is not proven no-drive')
    for before,after in [('2026-09-20T14:08:00','2026-09-20T14:09:00'),('2026-09-20T14:09:00','2026-09-20T14:10:00'),('2026-09-20T09:59:00','2026-09-20T10:00:00'),('2026-09-20T19:59:00','2026-09-20T20:00:00'),('2026-09-20T14:59:00','2026-09-20T15:00:00'),('2026-09-20T23:58:00','2026-09-20T23:59:00'),('2026-11-30T19:19:00','2026-11-30T19:20:00'),('2026-11-30T19:20:00','2026-11-30T19:21:00'),('2026-11-30T21:09:00','2026-11-30T21:10:00'),('2026-11-30T21:17:00','2026-11-30T21:18:00')]:
        t=TraceTag();assert state(t)=={'enabled':1,'limit':0,'count':0,'flags':0,'busy_delay_budget_seconds':10}
        sync(t,before);baseline(t);old=full(t);assert old==reference(before)
        allocations=dict(t.live_allocations);tick(t,60)
        result=check_partial(t,old,reference(after),lut);assert state(t)['count']==1
        assert t.live_allocations==allocations
        cases.append({'before':before,'after':after,**result})
        print('PASS digital transition',before,after,flush=True)
    checks.append('Ten compiled-digit transitions include the photographed 21:09 to 21:10 and an add-only 21:17 to 21:18: unchanged target plane, synthetic OLD reference with exactly a radius-one neighborhood of disappearing strokes excluding all target black, no red overlap, clipped time-plus-halo extent, nominal final black image unchanged and no halo for add-only transitions')
    t=TraceTag();sync(t,'2026-09-20T14:28:00');baseline(t);full(t)
    allocations=dict(t.live_allocations);last_mask=clock_mask(reference('2026-09-20T14:28:00')[0])
    for n in range(1,13):
        tick(t,n*60);new_mask,old_mask=planes(t)
        assert values(t,0x32)==[lut] and not values(t,0x18)
        assert values(t,0x22)==[bytes([0xc7]),bytes([0xc3])]
        expected_old,extra=halo_old_mask(last_mask,new_mask)
        assert old_mask==expected_old,'Continuous refresh used a stale old-minute mask or wrong erase halo'
        assert state(t)=={'enabled':1,'limit':0,'count':n,'flags':BASELINE|LAST_PARTIAL,'busy_delay_budget_seconds':10}
        assert t.live_allocations==allocations;last_mask=new_mask
    assert last_mask==clock_mask(reference('2026-09-20T14:40:00')[0])
    fields=t.read32(0x200021d0)+t.allocations[1][1]-4
    assert bytes(t.uc.mem_read(fields,4))==bytes([1,12,0,BASELINE|LAST_PARTIAL])
    t.uc.mem_write(fields+1,bytes([254]))
    for rtc in (780,840):
        tick(t,rtc);assert values(t,0x32)==[lut] and state(t)['count']==255
        assert state(t)['flags']==BASELINE|LAST_PARTIAL
    checks.append('Default continuous limit 0 performs twelve consecutive partial updates with no periodic full refresh, derives each synthetic OLD halo reference from the actual previous-minute mask, keeps allocation stable and saturates its counter at 255 without wrapping or forcing a full')
    configure(t,limit=1);tick(t,840);full(t);tick(t,900)
    check_partial(t,reference('2026-09-20T14:42:00'),reference('2026-09-20T14:43:00'),lut)
    tick(t,960);full(t)
    configure(t,limit=5);tick(t,960);full(t)
    for n in range(1,6):
        tick(t,960+n*60);assert values(t,0x32)==[lut] and state(t)['count']==n
    tick(t,1320);full(t)
    configure(t,enabled=0,limit=0);tick(t,1320);full(t);tick(t,1380);full(t)
    for bad in (bytes([1,1,2]),bytes([1,1,15]),bytes([2,1,1]),bytes([1,2,1]),bytes([1,1])):
        assert t.request(0x7c,bad)[0][2]==3
    checks.append('Explicit one/five comparison limits still insert full refresh, disabled continuous policy remains full-only and other maintenance limits are rejected')
    print('PASS continuous refresh, counter saturation and comparison policies',flush=True)
    midnight=TraceTag();sync(midnight,'2026-09-20T23:59:00');baseline(midnight);old=full(midnight)
    tick(midnight,60);new=full(midnight);assert new==reference('2026-09-21T00:00:00') and old[1]!=new[1]
    sync(midnight,'2026-09-21T00:03:00');tick(midnight,60);assert not midnight.packets;tick(midnight,62);full(midnight)
    tick(midnight,240);full(midnight)
    for profile in (midnight.screen(transform=3),midnight.screen(color=1),bytes([1,0x20,0,2,27])+midnight.screen()[5:]):
        assert midnight.request(8,profile)[0][2]==0 and not state(midnight)['flags']&BASELINE
        tick(midnight,midnight.read32(0x40092008)+60)
        assert values(midnight,0x32)!=[lut] and not state(midnight)['flags']&BASELINE
    assert midnight.request(8,midnight.screen())[0][2]==0
    assert midnight.request(9,bytes([1]))[0][2]==0
    assert not state(midnight)['flags']&BASELINE
    assert midnight.request(9,bytes([2]))[0][2]==0 and state(midnight)['flags']==BASELINE
    assert midnight.call('ink_dispatch',[1])==1 and not state(midnight)['flags']&BASELINE
    checks.append('Midnight, time jumps, skipped minutes, transform/color/scale changes, calendar and original FFF1 invalidate the baseline and retain full-refresh behavior')
    image=Tag();sync(image,'2026-09-20T14:28:00');image.request(9,bytes([2]));assert state(image)['flags']==BASELINE
    image.begin(bytes([255])*5512);assert not state(image)['flags']&BASELINE
    assert image.request(19,transaction=9)[0][2]==0
    image.call('ink_dispatch',[0]);assert not state(image)['flags']&BASELINE
    assert image.request(9,bytes([2]))[0][2]==0 and state(image)['flags']==BASELINE
    checks.append('Image transfer/abort keeps native clock paused; explicit return to clock establishes a new full baseline')
    low=TraceTag();sync(low,'2026-09-20T14:28:00');baseline(low);full(low)
    low.write32(0x40095028,512);tick(low,60);assert not low.packets and state(low)['flags']&LOW_VOLTAGE
    low.call('ink_event_pend',[0x200009dc,0,1,0xffffffff]);assert low.wait_timeout==6000000
    tick(low,120);assert not low.packets
    low.write32(0x40095028,768);tick(low,180);full(low)
    for raw_temp in (14*256,36*256,0xffffffff):
        low.write32(0x40095030,raw_temp);tick(low,low.read32(0x40092008)+60);full(low)
    checks.append('Valid VDDS below 2.5 V defers automatic rendering without tight wake loops or forced full fallback; recovery after skipped minutes rebuilds fully; die-temperature gate excludes partial')
    faults=[]
    for stage in ('initial','reset','update','shutdown'):
        f=TraceTag();sync(f,'2026-09-20T14:28:00');baseline(f);full(f);f.fault_stage=stage
        tick(f,60);assert state(f)['flags']==FAULT and not state(f)['enabled']
        assert f.gpio[20]==1 and f.gpio[10]==0 and not f.read8(0x200009d2)
        assert f.busy_reads>=1001
        assert not values(f,0x10)
        if stage in ('initial','reset'):assert not f.activations
        if stage=='update':assert f.activations==[0xc7]
        if stage=='shutdown':assert f.activations==[0xc7,0xc3]
        commands=len(f.packets);f.fault_stage=None;tick(f,120);assert not f.packets
        assert f.request(1)[0][2]==0 and f.request(4)[0][2]==0
        for opcode,payload in ((9,bytes([2])),(10,bytes([1])),(16,b''),(18,b'')):
            assert f.request(opcode,payload)[0][2]==8
        assert f.call('ink_dispatch',[1])==0
        assert f.request(0x7c,bytes([1,1,1]))[0][2]==8
        assert f.request(0x28)[0][2]==0 and not f.packets
        faults.append({'stage':stage,'panel_commands_before_fault':commands,'latched_until_mcu_reset':True})
        print('PASS timeout',stage,flush=True)
    checks.append('Four BUSY-stuck stages stop all subsequent EPD commands, cut panel power, latch fault through native/FFF1/maintenance paths and retain BLE plus NFC queries')
    waiting=Tag();waiting.call('ink_event_pend',[0x200009dc,0,1,0xffffffff]);assert waiting.wait_timeout==0xffffffff
    sync(waiting,'2026-09-20T14:28:17');waiting.call('ink_event_pend',[0x200009dc,0,1,0xffffffff]);assert waiting.wait_timeout==200000
    waiting.call('ink_dispatch',[0]);assert waiting.display_count==0;waiting.request(9,bytes([2]));waiting.call('ink_event_pend',[0x200009dc,0,1,0xffffffff]);assert waiting.wait_timeout==4300000
    waiting.call('ink_event_pend',[0x200009dc,0,1,17]);assert waiting.wait_timeout==17
    waiting.request(9,bytes([1]));waiting.call('ink_event_pend',[0x200009dc,0,1,0xffffffff]);assert waiting.wait_timeout==(3600-28*60-17)*100000
    assert waiting.request(0x71,bytes([1,1]))[0][2]==0
    waiting.call('ink_event_pend',[0x200009dc,0,1,0xffffffff]);assert waiting.wait_timeout==100000
    waiting.subscribe(2);waiting.call('ink_event_pend',[0x200009dc,0,1,0xffffffff]);assert waiting.wait_timeout>100000
    wrap=Tag();wrap.write32(0x40092008,0xfffffffc);sync(wrap,'2026-09-20T14:28:55');wrap.call('ink_dispatch',[0]);wrap.write32(0x40092008,3)
    wrap.call('ink_event_pend',[0x200009dc,0,1,0xffffffff]);assert wrap.wait_timeout==1
    wrap.call('ink_dispatch',[0]);wrap.call('ink_event_pend',[0x200009dc,0,1,0xffffffff]);assert wrap.wait_timeout==5800000
    checks.append('Unsynced indefinite wait, immediate pending draw, precise minute/hour deadlines, caller timeout, LED deadline, CCCD cancellation and RTC wrap are preserved')
    probe=TraceTag();minimum=[0xffffffff];queued=[False]
    def monitor(uc,address,size,user):
        if probe.current_stack==0x20002080:minimum[0]=min(minimum[0],uc.reg_read(UC_ARM_REG_SP))
    token=probe.uc.hook_add(UC_HOOK_BLOCK,monitor)
    sync(probe,'2026-09-20T14:28:00');baseline(probe);full(probe)
    ndef=bytes.fromhex('d101bc5504')+b'x'*187
    assert probe.request(0x2b,bytes.fromhex('01c000')+ndef)[0][2]==0
    commands=[bytes.fromhex(s) for s in ('00a4040007d276000085010100','00a4000c02e104','00b0000002','00b00002c0')]
    rf={'sent':len(probe.nfc_rf_sent),'block':0,'new':True,'reads':bytearray(),'reading':False}
    probe.nfc_registers[6]=0
    def during_sleep(t):
        if len(t.nfc_rf_sent)>rf['sent']:
            last=t.nfc_rf_sent[-1];rf['sent']=len(t.nfc_rf_sent)
            if rf['reading']:rf['reads'].extend(last[1:])
            rf['block']=(last[0]&1)^1
            if last[0]&16:t.nfc_receive(bytes([0xa2|rf['block']]));return
        if commands:
            apdu=commands.pop(0);rf['reading']=not commands
            t.nfc_receive(bytes([2|rf['block']])+apdu,rf['new']);rf['new']=False
        if not queued[0]:
            def callback():
                assert t.request(4,transaction=77,dispatch=False)==0;queued[0]=True
            t.emulated_callback=callback;t.uc.emu_stop()
    probe.on_task_sleep=during_sleep;allocations=dict(probe.live_allocations);minimum[0]=0xffffffff
    tick(probe,60);probe.on_task_sleep=None
    if len(probe.nfc_rf_sent)>rf['sent'] and rf['reading']:rf['reads'].extend(probe.nfc_rf_sent[-1][1:])
    assert bytes(rf['reads'])==ndef+bytes.fromhex('9000'),bytes(rf['reads']).hex()
    assert queued[0] and values(probe,0x32)==[lut]
    probe.call('ink_dispatch',[2]);assert probe.drain()[0][:3]==bytes([4,77,0])
    assert probe.live_allocations==allocations and minimum[0]>=0x20001d50
    probe.uc.hook_del(token)
    checks.append('Compiled partial GPIO/SPI path cooperates with a chained 192-byte NFC read and queued BLE status during original task sleeps without persistent allocation or task-stack overflow in the model')
    report={'result':'PASS','candidate_sha256':probe.audit['candidate_sha256'],'implementation':'EXPERIMENTAL_CLOCK_DIFFERENTIAL','hardware_validation':'NOT_TESTED','default_partial_limit':0,'continuous_limit_value':0,'continuous_minutes_tested':12,'counter_saturation_tested':True,'maintenance_limits':[0,1,5],'checks':checks,'digit_cases':cases,'fault_injection':faults,'waveform_revision':4,'erase_precondition_timing_before':3,'erase_precondition_timing_after':6,'erase_phase_timing_before':12,'erase_phase_timing_after':15,'changed_lut_indices_from_v018':[36,46],'changed_lut_indices_from_v019':[],'erase_halo_radius_pixels':1,'old_plane_role':'synthetic previous-time reference plus white erase halo, excluding all target black pixels','nominal_erase_code_duration_units':{'before':erase_before,'after':erase_after,'charge_balance_proven':False},'previous_lut_sha256':hashlib.sha256(previous_lut).hexdigest(),'golden_lut_address':'0x1459c','golden_source_sha256':probe.audit['baseline_sha256'],'legacy_lut_source_sha256':provenance['sha256'],'lut_sha256':hashlib.sha256(lut).hexdigest(),'partial_and_nfc_stack_minimum':hex(minimum[0]),'observed_stack_headroom_bytes':minimum[0]-0x20001d50,'core_bytes':probe.allocations[1][1],'elapsed_seconds':round(time.monotonic()-start,3),'limitations':'Digital transition model only: physical controller identity, LUT suitability, pigment motion/red retention, charge balance, real BUSY timing, panel temperature, radio preemption and energy savings have NOT been measured. User photo confirms residue on v0.1.9 after automatic 21:09 to 21:10; v0.1.10 changes only synthetic OLD mask coverage with the same v0.1.9 LUT. Physical halo effectiveness and side effects have NOT been tested or qualified. Both old/new planes are fully rewritten after power cycling; no framebuffer is allocated on device.'}
    (ROOT/'release/clock-partial-report.json').write_text(json.dumps(report,indent=2)+chr(10))
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
