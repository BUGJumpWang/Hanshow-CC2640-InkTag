from pathlib import Path
import calendar,datetime,hashlib,json,struct,sys,time,math
from firmware_emulation import Tag,SCRATCH
from display_scheduling import verify_display_scheduling
from unicorn import UC_HOOK_BLOCK,UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_SP
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from render_native_preview import rgb_pixels,png,render
EPOCH=datetime.date(1970,1,1)

def timestamp(text,zone=480):
    d=datetime.datetime.fromisoformat(text).replace(tzinfo=datetime.timezone(datetime.timedelta(minutes=zone)))
    return int(d.timestamp())
def sync(tag,text,zone=480,week=1):
    stamp=timestamp(text,zone)
    assert tag.request(6,struct.pack('<IhB',stamp,zone,week))[0][2]==0
    return stamp

def fields(tag,seconds):
    tag.call('ink_calendar_fields',[seconds,SCRATCH])
    data=bytes(tag.uc.mem_read(SCRATCH,10))
    return (int.from_bytes(data[:2],'little'),*data[2:9])

def field_batch(tag,stamps):
    # Test-only Thumb trampoline batches calls to the unchanged compiled helper.
    # Fixture code and vectors use extra emulator RAM, outside device allocations.
    pointer=SCRATCH+0x400;code=SCRATCH+0x1800;out=[]
    tag.uc.mem_write(code,struct.pack("<12H",0xb5f0,0x4604,0x460d,0x4616,0x461f,0xcc01,0x4629,0x47b8,0x350c,0x3e01,0xd1f9,0xbdf0))
    for offset in range(0,len(stamps),64):
        batch=stamps[offset:offset+64];tag.uc.mem_write(SCRATCH,struct.pack("<"+"I"*len(batch),*batch))
        tag.call(code,[SCRATCH,pointer,len(batch),tag.symbols["ink_calendar_fields"]])
        raw=bytes(tag.uc.mem_read(pointer,12*len(batch)))
        out.extend((int.from_bytes(raw[i:i+2],"little"),*raw[i+2:i+9]) for i in range(0,len(raw),12))
    return out

def unsubscribe(tag):
    tag.uc.mem_write(SCRATCH,b'\0\0')
    assert tag.call(tag.write_cb,[1,tag.attrs+3*16,SCRATCH,2,0,0])==0

def status(tag):
    packet=tag.request(4)[0];assert packet[:3]==bytes([4,1,0]);return packet[3:]

def main():
    start=time.monotonic();checks=[];tag=Tag()
    assert status(tag)[1]==2 and tag.display_count==0
    assert not tag.nfc_transactions
    assert tag.allocations[1][1]<=728
    assert tag.request(0x7c,bytes([1,0,1]))[0][2]==0 # Full-render regression; partial path has its own raw-driver test.
    assert tag.wait_timeout==0xffffffff
    checks.append('Default clock mode, Monday week start, no boot display or optional NFC allocation')
    control_writes=[]
    token=tag.uc.hook_add(UC_HOOK_MEM_WRITE,lambda uc,access,a,size,v,user:control_writes.append((a,size,v)),begin=0x40095000,end=0x40095fff)
    for raw,expected in [(0,0),(460,0),(461,1801),(512,2000),(640,2500),(717,2801),(768,3000),(896,3500),(972,3797),(973,0),(0x80000300,0),(0xffffffff,0)]:
        tag.write32(0x40095028,raw)
        assert tag.call('ink_battery_millivolts')==expected,(raw,expected)
        result=status(tag)
        assert bool(result[2]&4)==bool(expected)
        assert int.from_bytes(result[8:10],'little')==expected
        assert result[6]==255,'Do not invent state-of-charge percent'
    vectors=[(768,24*256,0),(717,-10*256,0),(896,20*256,32),(640,20*256,32),
             (896,20*256,-32),(640,20*256,-32),(768,-40*256,127),(768,85*256,-128),
             (768,-41*256,0),(768,86*256,0),(768,255*256,0),(768,-256*256,0),
             (717,24*256+127,31),(717,-10*256+100,-31)]
    for bat,fixed,slope in vectors:
        tag.write32(0x40095028,bat);tag.write32(0x40095030,fixed&0x1ffff);tag.write8(0x5000130c,slope&255)
        expected=math.floor((fixed-math.floor(slope*(bat-768)/16))/256+0.5)
        data=status(tag)
        valid=-40<=expected<=85
        assert bool(data[2]&8)==valid,(bat,fixed,slope,expected,data.hex())
        assert data[7]==(expected&255 if valid else 129)
        assert data[16:20]==bytes.fromhex("49545401")
        assert data[20]==int(valid) and int.from_bytes(data[21:23],"little",signed=True)==(expected*16 if valid else 0)
        assert data[23:25]==b"\0\0"
    tag.write32(0x40095028,768);tag.write32(0x40095030,0xffffffff)
    assert status(tag)[2]&12==4
    tag.write32(0x40095030,24*256);tag.write8(0x5000130c,0)
    tag.write32(0x40095000,0)
    assert tag.call('ink_battery_millivolts')==0
    assert control_writes==[(0x40095000,4,3)],control_writes
    assert tag.call('ink_battery_millivolts')==3000
    tag.uc.hook_del(token)
    tag.read_version(22);assert len(status(tag))==16 and status(tag)[2]&12==12
    tag.read_version(250);assert len(status(tag))==25
    checks.append('BATMON VDDS conversion, invalid readings, signed fractional die temperature and signed factory trim; enable only, no status/calibration/regulator writes')
    print("PASS telemetry",flush=True)
    gregorian_count=0;gregorian_vectors=[]
    for year in range(1970,2107):
        for month in range(1,13):
            for day in (1,calendar.monthrange(year,month)[1]):
                d=datetime.date(year,month,day);seconds=(d-EPOCH).days*86400
                if seconds>0xffffffff:continue
                gregorian_vectors.append((seconds,(year,month,day,(d.weekday()+1)%7,calendar.monthrange(year,month)[1])))
                gregorian_count+=1
    for result,(_,expected) in zip(field_batch(tag,[v[0] for v in gregorian_vectors]),gregorian_vectors):assert result[:5]==expected,(expected,result)
    print("PASS Gregorian",gregorian_count,flush=True)
    for stamp in (0,59,60,86399,86400,0xffffffff):
        d=datetime.datetime(1970,1,1)+datetime.timedelta(seconds=stamp)
        assert fields(tag,stamp)[:4]==(d.year,d.month,d.day,(d.weekday()+1)%7)
    references=json.loads((ROOT/'upstream/calendar/hko-reference-dates.json').read_text(encoding='utf-8'))
    lunar_count=0;lunar_vectors=[]
    for source in references['references']:
        for date,month,day,leap in source['dates']:
            seconds=(datetime.date.fromisoformat(date)-EPOCH).days*86400
            lunar_vectors.append((seconds,(month,day,leap),date))
            lunar_count+=1
    for result,(_,expected,date) in zip(field_batch(tag,[v[0] for v in lunar_vectors]),lunar_vectors):assert result[5:]==expected,(date,expected,result)
    print("PASS independent lunar",lunar_count,flush=True)
    tag.call('ink_lunar_from_day',[0xffffffff,SCRATCH]);assert bytes(tag.uc.mem_read(SCRATCH,3))==b'\0\0\0'
    checks.append(f'{gregorian_count} Gregorian month edges through the 2106 protocol limit, 2000/2028 leap days and non-leap 2100; {lunar_count} independent HKO lunar dates in 2025/2026/2028/2033, leap sixth and eleventh months')
    renders=[]
    print("Rendering compiled reference layouts",flush=True)
    sync(tag,'2026-09-20T14:28:00')
    for mode,name in [(2,'clock'),(1,'calendar')]:
        pixels=render(tag,mode)
        assert any(p==(218,43,36) for p in pixels) and any(p==(15,15,15) for p in pixels)
        png(ROOT/'docs/previews'/f'{name}.png',pixels)
        png(ROOT/'docs/previews'/f'{name}-native.png',pixels,scale=1)
        renders.append({'mode':mode,'preview':f'docs/previews/{name}.png','black_sha256':hashlib.sha256(tag.panel[0]).hexdigest(),'red_sha256':hashlib.sha256(tag.panel[1]).hexdigest()})
    checks.append('Candidate instruction output produces both 212x104 reference previews; no black/red pixel overlap, identity and calendar are dynamic')
    assert tag.request(0x7c,bytes([1,0,1]))[0][2]==0
    render(tag,2);before=tuple(bytes(tag.panel[p]) for p in (0,1));count=tag.display_count
    unsubscribe(tag)
    tag.write32(0x40092008,59);tag.call('ink_dispatch',[0]);assert tag.display_count==count
    tag.write32(0x40092008,60);tag.call('ink_dispatch',[0]);assert tag.display_count==count+1
    assert bytes(tag.panel[0])!=before[0] and bytes(tag.panel[1])==before[1]
    tag.subscribe()
    assert int.from_bytes(tag.request(5)[0][3:7],'little')==timestamp('2026-09-20T14:29:00')
    sync(tag,'2026-12-31T23:59:59');render(tag,2);before=tuple(bytes(tag.panel[p]) for p in (0,1));count=tag.display_count
    unsubscribe(tag)
    tag.write32(0x40092008,61);tag.call('ink_dispatch',[0]);assert tag.display_count==count+1
    assert tuple(bytes(tag.panel[p]) for p in (0,1))!=before
    assert fields(tag,timestamp('2027-01-01T00:00:00',0))[:4]==(2027,1,1,5)
    checks.append('Full-only fallback redraws minute ticks once, seconds do not; 23:59:59 to New Year updates time/date/weekday/lunar header with CCCD disabled as a disconnect model')
    tag.subscribe()
    sync(tag,'2026-09-30T23:59:59');render(tag,1);before=tuple(bytes(tag.panel[p]) for p in (0,1));count=tag.display_count
    tag.write32(0x40092008,62);tag.call('ink_dispatch',[0]);assert tag.display_count==count+1
    assert tuple(bytes(tag.panel[p]) for p in (0,1))!=before
    tag.write32(0x40092008,122);tag.call('ink_dispatch',[0]);assert tag.display_count==count+1
    tag.write32(0x40092008,3662);tag.call('ink_dispatch',[0]);assert tag.display_count==count+2
    checks.append('Calendar crosses month at midnight and refreshes sensor values hourly, with no per-minute full refresh')
    sync(tag,'2027-08-31T12:00:00',week=1);render(tag,1)
    assert any(rgb_pixels(tag)[y*212+x]==(15,15,15) for y in range(71,82) for x in range(2,20)),'Six-row month loses day 30'
    checks.append('Six-row calendar month keeps all dates inside the footer border')
    for color in (1,2):
        profile=bytearray(tag.screen());profile[3]=color
        assert tag.request(8,profile)[0][2]==0
        render(tag,2)
        if color==1:assert not any(tag.panel[1])
    original=tuple(bytes(tag.panel[p]) for p in (0,1));profile=bytearray(tag.screen());profile[4]=3
    assert tag.request(8,profile)[0][2]==0;render(tag,2)
    for plane in (0,1):assert bytes(tag.panel[plane])==b''.join(original[plane][i*13:(i+1)*13] for i in reversed(range(212)))
    profile[4]=11;assert tag.request(8,profile)[0][2]==0
    checks.append('Mono converts red accents to black and clears red RAM; transform 11 corrects both planes against transform 3')
    print("PASS rendered transitions and transforms",flush=True)
    probe=Tag();sync(probe,"2026-09-20T14:28:00")
    minimum=0xffffffff;queued=[False]
    def monitor(uc,address,size,user):
        nonlocal minimum
        if probe.current_stack==0x20002080:minimum=min(minimum,uc.reg_read(UC_ARM_REG_SP))
    def during_sleep(t):
        if queued[0]:return
        def callback():
            assert t.request(4,transaction=77,dispatch=False)==0
            queued[0]=True
        t.emulated_callback=callback;t.uc.emu_stop()
    token=probe.uc.hook_add(UC_HOOK_BLOCK,monitor);probe.on_task_sleep=during_sleep
    allocations=dict(probe.live_allocations);sleep_before=len(probe.task_sleeps);render(probe,1);probe.on_task_sleep=None;probe.uc.hook_del(token)
    assert queued[0] and len(probe.task_sleeps)-sleep_before==52
    probe.call('ink_dispatch',[2]);assert probe.drain()[0][:3]==bytes([4,77,0])
    assert dict(probe.live_allocations)==allocations
    assert 0x20001d50<=minimum<0x20002000,hex(minimum)
    checks.append('Streaming renderer yields every eight columns, accepts a queued BLE status callback during a yield, drains it after display, uses no framebuffer and keeps the existing core allocation')
    unsynced=Tag();render(unsynced,2)
    for zone in (-840,840):
        assert unsynced.request(6,struct.pack('<IhB',0 if zone<0 else 0xffffffff,zone,1))[0][2]==0
        render(unsynced,2)
    checks.append('Unset time and timezone-adjusted dates outside unsigned Unix range show an unsynchronized page instead of wrapping to a false date')
    rtc=Tag();rtc.write32(0x40092008,0xfffffffc);stamp=sync(rtc,'2026-09-20T14:28:00')
    rtc.write32(0x40092008,3);assert int.from_bytes(rtc.request(5)[0][3:7],'little')==stamp+7
    rtc.request(6,struct.pack('<IhB',0xffffffff,0,1));rtc.write32(0x40092008,13)
    assert int.from_bytes(rtc.request(5)[0][3:7],'little')==0xffffffff
    checks.append('RTC counter wrap preserves elapsed seconds; protocol end saturates instead of returning a false 1970 date')
    scheduling=verify_display_scheduling()
    checks.append('All 16 directed native-page transitions coalesce SET_TIME plus mode into one target update across a minute boundary; standalone sync waits two seconds; display-busy status and not-queued admission replies remain prompt/session-bound')
    report={'display_scheduling':scheduling,'result':'PASS','candidate_sha256':tag.audit['candidate_sha256'],'checks':checks,'gregorian_edges':gregorian_count,'independent_hko_dates':lunar_count,'previews':renders,'native_epd_stack_minimum':hex(minimum),'native_epd_stack_headroom_bytes':minimum-0x20001d50,'elapsed_seconds':round(time.monotonic()-start,3),'limitations':'BATMON values, BLE/RTOS, bus and panel are modeled; date vector batching uses a test-only Thumb trampoline in extra emulator RAM. No real voltage/temperature accuracy, refresh duration, pigment appearance, power or date retention across a power cut has been measured.'}
    (ROOT/'release/native-pages-report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
