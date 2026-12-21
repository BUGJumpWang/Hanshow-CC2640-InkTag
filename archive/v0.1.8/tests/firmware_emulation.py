from pathlib import Path
import json, struct, sys, time, zlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'/'deps'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import *
from hex_image import read_hex

ROOT=Path(__file__).resolve().parents[1]
REGS=[UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3]
SCRATCH=0x20006000
STOP=0x1fff0

class Tag:
    def __init__(self, factory_address=bytes.fromhex('e454e832daa4'), nfc_connected=True, nfc_pins_available=True, golden_heap_reserve=None, firmware=None, bootstrap=True):
        self.uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
        self.uc.mem_map(0,0x20000)
        self.uc.mem_map(0x20000000,0x10000)
        self.uc.mem_map(0x40092000,0x1000)
        self.uc.mem_map(0x40095000,0x1000)
        self.uc.mem_write(0x40095000,struct.pack("<I",3))
        self.uc.mem_write(0x40095028,struct.pack("<I",768))
        self.uc.mem_write(0x40095030,struct.pack("<I",24*256))
        self.uc.mem_map(0x50001000,0x1000)
        self.uc.mem_write(0x500012e8,factory_address)
        self.uc.mem_write(0x5000130c,b'\x00')
        self.uc.mem_write(0,b'\xff'*0x20000)
        self.audit=firmware[0] if firmware else json.loads((ROOT/'release/audit.json').read_text())
        memory=firmware[1] if firmware else read_hex(ROOT/'release'/self.audit['candidate'])
        for start,end in [(0,0x1d000),(0x1f000,0x20000)]:
            self.uc.mem_write(start,bytes(memory.get(i,255) for i in range(start,end)))
        self.symbols=firmware[2] if firmware else json.loads((ROOT/'build/symbols.json').read_text())
        self.golden_heap=golden_heap_reserve is not None
        self.heap_limit=0x20004000
        self.allocation_failures=[]
        self.allocations=[];self.live_allocations={};self.peak_heap_bytes=0;self.registrations=[]
        self.queued=[];self.notifications=[];self.posts=[];self.epd_calls=[]
        self.panel={0:bytearray(),1:bytearray()};self.plane=0;self.display_count=0
        self.fail_notification=False;self.legacy_calls=0;self.wait_timeout=None;self.raw_hardware=False
        self.last_command=None;self.gpio={};self.gpio_history=[];self.spi_commands=[];self.minimum_sp=0xffffffff;self.monitor_stack=False
        self.clock_partial_mode=False;self.pending_update=0
        self.identity_calls=[];self.scan_response=b'';self.gap_name=b'';self.pin_open_tables=[]
        self.factory_calls=[]
        self.nfc_connected=nfc_connected;self.nfc_pins_available=nfc_pins_available
        self.nfc_selected=False;self.nfc_transactions=[];self.nfc_bytes=[]
        self.nfc_bits=0;self.nfc_in=0;self.nfc_out=0;self.nfc_input=1;self.nfc_irq=1
        self.nfc_eeprom=bytearray(b'\xff'*1024)
        self.nfc_eeprom[:9]=bytes.fromhex('051122be3344556644')
        self.nfc_registers={14:0x2b,13:0x0c,10:255,11:255,12:255}
        self.nfc_eeprom[0x390:0x3a0]=bytes(range(0xb0,0xc0))
        self.nfc_eeprom[0x3a0:0x3a4]=bytes.fromhex('44000400')
        self.nfc_eeprom[0x3b0:0x3b8]=bytes.fromhex('05720ca88178005a')
        self.nfc_fifo=bytearray();self.nfc_rf_sent=[];self.nfc_eeprom_writes=[]
        self.nfc_unlocked=False;self.nfc_write_fail=False;self.nfc_receiving=False
        self.nfc_callback=0;self.nfc_pin_handle=0;self.nfc_pin_irq=0;self.task_sleeps=[];self.on_task_sleep=None
        self.write32(0x200007a0,0x200007a8)
        self.write8(0x20004f69,2)
        self.write32(0x200009d8,0x200009dc)
        self.write32(0x200009d4,0xb189)
        self.uc.mem_write(0x200008cc,factory_address)
        for address in [0x740e,0x7410,0x776e,0x6260,0x6258,0xb188,0xb9f4,
                        0xbf3c,0xbe3e,0xbe64,0xbe8a,0xbcc2,0xbf30,0xbec2,0xbf00,0xb918,0xac60,
                        0xbc34,0xbc42,0xbc54,0xbcba,0x9226,0x9260,0x6270,0xc91c,0x90de,0xbc2c,0x9296,0x92c6,0x7412,0x6e76,0x6e8c]:
            self.uc.hook_add(UC_HOOK_CODE,self.api,begin=address,end=address)
        self.uc.hook_add(UC_HOOK_CODE,self.count_legacy,begin=0xb624,end=0xb624)
        self.uc.hook_add(UC_HOOK_CODE,self.stop,begin=STOP,end=STOP)
        self.uc.mem_write(SCRATCH,bytes.fromhex('000102030405'))
        self.call('ink_factory_bdaddr',[0x10,0x1000b5a1,SCRATCH])
        self.call('ink_event_pend',[0x200009dc,0,1,0xffffffff])
        assert self.wait_mask==3 and self.wait_timeout==0xffffffff
        if self.golden_heap:
            self.call(0x6ea3)
            if golden_heap_reserve:
                assert self.call(0x740f,[golden_heap_reserve]),'Invalid golden heap reservation'
        self.call('ink_register',[0xffffffff])
        self.state=self.read32(0x200021d0)
        if not bootstrap:return
        assert len(self.registrations)==2
        assert self.registrations[0][0:2]==(0x20000af4,5)
        self.attrs,self.attr_count,self.callbacks=self.registrations[-1]
        assert self.attr_count==6
        self.state=self.read32(0x200021d0)
        self.read_cb=self.read32(self.callbacks)
        self.write_cb=self.read32(self.callbacks+4)
        self.configure_legacy_attributes()
        self.read_version(250)
        self.subscribe()

    def read8(self,a):return self.uc.mem_read(a,1)[0]
    def read16(self,a):return struct.unpack('<H',self.uc.mem_read(a,2))[0]
    def read32(self,a):return struct.unpack('<I',self.uc.mem_read(a,4))[0]
    def write8(self,a,n):self.uc.mem_write(a,bytes([n]))
    def write16(self,a,n):self.uc.mem_write(a,struct.pack('<H',n))
    def write32(self,a,n):self.uc.mem_write(a,struct.pack('<I',n))
    def arg(self,n):return self.uc.reg_read(REGS[n]) if n<4 else self.read32(self.uc.reg_read(UC_ARM_REG_SP)+(n-4)*4)
    def ret(self,value=0):
        self.uc.reg_write(UC_ARM_REG_R0,value)
        self.uc.reg_write(UC_ARM_REG_PC,self.uc.reg_read(UC_ARM_REG_LR))
    def stop(self,uc,address,size,user):uc.emu_stop()
    def count_legacy(self,uc,address,size,user):self.legacy_calls+=1
    def call(self,name,args=(),stack=0x20002080,stop=None):
        target=self.symbols[name] if isinstance(name,str) else name
        self.current_stack=stack
        for index,register in enumerate(REGS):self.uc.reg_write(register,args[index] if index<len(args) else 0)
        self.uc.reg_write(UC_ARM_REG_SP,stack)
        for index,value in enumerate(args[4:]):self.write32(stack+index*4,value)
        self.uc.reg_write(UC_ARM_REG_LR,STOP|1)
        token=None
        if stop is not None:token=self.uc.hook_add(UC_HOOK_CODE,self.stop,begin=stop,end=stop)
        try:
            while True:
                self.uc.emu_start(target|1,STOP,timeout=30000000,count=40000000)
                callback=getattr(self,'emulated_callback',None)
                if callback is None:break
                self.emulated_callback=None
                context=self.uc.context_save();current=self.current_stack
                try:callback()
                finally:self.uc.context_restore(context);self.current_stack=current
                target=self.uc.reg_read(UC_ARM_REG_PC)
        except Exception as exc:raise RuntimeError(f'{name}: PC={self.uc.reg_read(UC_ARM_REG_PC):#x} SP={self.uc.reg_read(UC_ARM_REG_SP):#x}: {exc}') from exc
        finally:
            if token is not None:self.uc.hook_del(token)
        pc=self.uc.reg_read(UC_ARM_REG_PC)&~1
        assert pc in (STOP,stop),f'Function did not return: {name}, PC={pc:#x}'
        if stop is None:assert self.uc.reg_read(UC_ARM_REG_SP)==stack,f'Stack imbalance in {name}'
        return self.uc.reg_read(UC_ARM_REG_R0)

    def nfc_update_irq(self):
        self.nfc_irq=0 if self.nfc_registers.get(7,0)&~self.nfc_registers.get(10,255) else 1

    def nfc_receive(self,frame,new_session=False,aux=0):
        assert len(frame)<=30
        self.nfc_fifo=bytearray(frame+b'\x00\x00')
        self.nfc_registers[7]=0x10|(0x40 if new_session else 0)|(1 if aux else 0)
        self.nfc_registers[9]=aux;self.nfc_update_irq()

    def nfc_apply(self,packet):
        if not self.nfc_connected:return
        command=packet[0];mode=command>>5
        if packet==b'\xce\x55':self.nfc_unlocked=True
        elif mode==0 and len(packet)==2:
            reg=command&15;self.nfc_registers[reg]=packet[1]
            assert reg!=14,'RegulatorConfig must never be written'
            if reg==1:self.nfc_fifo.clear()
            elif reg==4 and packet[1]==0x55:
                self.nfc_rf_sent.append(bytes(self.nfc_fifo));self.nfc_fifo.clear()
                self.nfc_registers[7]=self.nfc_registers.get(7,0)|8
            self.nfc_update_irq()
        elif mode==2:
            assert self.nfc_unlocked and len(packet)==6
            at=((command&3)<<8)|packet[1]
            assert at in (0x3a0,0x3b0,0x3b4),'Only RF protocol pages may be programmed'
            self.nfc_unlocked=False
            if self.nfc_write_fail:self.nfc_registers[9]=0x40
            else:
                self.nfc_eeprom[at:at+4]=packet[2:];self.nfc_eeprom_writes.append((at,packet[2:]))
                self.nfc_registers[9]=0x80
        elif mode==4:self.nfc_fifo.extend(packet[1:])

    def nfc_gpio(self,pin,value):
        previous=self.gpio.get(pin,0)
        self.gpio[pin]=value;self.gpio_history.append((pin,value))
        if pin==4:
            if not value and not self.nfc_selected:
                self.nfc_selected=True;self.nfc_bytes=[];self.nfc_bits=0;self.nfc_in=0;self.nfc_out=0
            elif value and self.nfc_selected:
                assert self.nfc_bits==0,'Partial SPI byte at CS release'
                self.nfc_transactions.append(bytes(self.nfc_bytes));self.nfc_selected=False
                self.nfc_apply(bytes(self.nfc_bytes))
        elif pin==6 and self.nfc_selected and previous==1 and value==0:
            self.nfc_input=(self.nfc_out>>(7-self.nfc_bits))&1 if self.nfc_connected else 1
            self.nfc_in=(self.nfc_in<<1)|self.gpio.get(5,0);self.nfc_bits+=1
            if self.nfc_bits==8:
                self.nfc_bytes.append(self.nfc_in);self.nfc_bits=0;self.nfc_in=0
                command=self.nfc_bytes[0];mode=command>>5
                if mode==1:
                    reg=command&15
                    if reg==7:assert not self.nfc_receiving,'Contact read of MainIrq interrupted RF reception'
                    self.nfc_out=len(self.nfc_fifo) if reg==2 else self.nfc_registers.get(reg,0)
                    if reg==7:self.nfc_registers[7]=0;self.nfc_update_irq()
                elif mode==5:self.nfc_out=self.nfc_fifo.pop(0) if self.nfc_fifo else 0
                elif mode==3 and len(self.nfc_bytes)>=2:
                    at=((command&3)<<8)+self.nfc_bytes[1]+len(self.nfc_bytes)-2
                    self.nfc_out=self.nfc_eeprom[at&1023]
                else:self.nfc_out=0

    def api(self,uc,address,size,user):
        a=[self.arg(i) for i in range(6)]
        if self.monitor_stack and self.current_stack==0x20002080:self.minimum_sp=min(self.minimum_sp,self.uc.reg_read(UC_ARM_REG_SP))
        if address in (0x6e76,0x6e8c):self.ret();return
        if address==0x7412:
            if self.golden_heap:return
            available=self.heap_limit-0x20003000-sum(self.live_allocations.values())
            self.uc.mem_write(a[0],struct.pack('<III',self.heap_limit-0x20003000,available,available))
            self.ret();return
        if address in (0x740e,0x7410) and self.golden_heap:return
        if address==0xbc2c:
            self.task_sleeps.append(a[0])
            if self.on_task_sleep:self.on_task_sleep(self)
            self.ret();return
        if address==0xbc42:return
        if address==0x9296:self.nfc_pin_irq=a[1];self.ret();return
        if address==0x92c6:self.nfc_callback=a[1];self.ret();return
        if address==0xbc34:
            if not self.raw_hardware and a[0]==20:
                self.clock_partial_mode=not bool(a[1])
                if not a[1]:self.panel={0:bytearray(),1:bytearray()};self.epd_calls.append(('partial-init',0))
            self.gpio[a[0]]=a[1];self.gpio_history.append((a[0],a[1]));self.ret();return
        if address==0x9260:
            self.nfc_gpio(a[1],a[2]);self.ret();return
        if address==0x9226:
            self.ret(self.nfc_input if a[0]==16 else self.nfc_irq if a[0]==13 else 0);return
        if address==0xbcba:
            if self.raw_hardware:return
            self.last_command=a[0]&255;self.spi_commands.append(self.last_command)
            if self.last_command==0x20 and self.pending_update==0xc7:
                self.display_count+=1;self.epd_calls.append(('partial-display',0))
            self.ret();return
        if not self.raw_hardware and address==0xbcc2 and self.clock_partial_mode and self.last_command not in (0x24,0x26):
            if self.last_command==0x22:self.pending_update=a[0]&255
            self.ret();return
        if self.raw_hardware:
            if address==0xbf3c:self.panel={0:bytearray(),1:bytearray()};self.epd_calls.append(('init',a[0]));return
            if address==0xbf30:self.display_count+=1;return
            if address==0x9226:self.ret(0);return
            if address==0xbc54:
                byte=a[0]&255
                if not self.gpio.get(11,1):self.last_command=byte;self.spi_commands.append(byte)
                elif self.last_command in (0x24,0x26):self.panel[int(self.last_command==0x26)].append(byte)
                self.ret();return
            if address in (0xbe3e,0xbe64,0xbe8a,0xbcc2,0xbec2,0xbf00):return
        if address==0x740e:
            result=0x20003000;size=(a[0]+7)&~7
            for address,count in sorted(self.live_allocations.items()):
                if result+size<=address:break
                result=address+count
            if result+size>self.heap_limit:
                self.allocation_failures.append(a[0]);self.ret(0);return
            self.live_allocations[result]=size
            self.peak_heap_bytes=max(self.peak_heap_bytes,sum(self.live_allocations.values()))
            self.allocations.append((result,a[0]));self.ret(result)
        elif address==0x7410:
            del self.live_allocations[a[0]];self.ret()
        elif address==0x776e:
            assert a[0]==0x10
            if a[1]==0x160bd:
                self.registrations.append((a[2],a[3],a[5]))
                for i in range(a[3]):self.write16(a[2]+16*i+10,0x20+len(self.registrations)*0x10+i)
                self.ret()
            elif a[1]==0x10010045:
                packet=a[3];length=self.read16(packet+2);pointer=self.read32(packet+4)
                data=bytes(self.uc.mem_read(pointer,length))
                assert length<=244
                if self.fail_notification:self.ret(0x15)
                else:self.notifications.append((a[2],self.read16(packet),data));self.ret()
            elif a[1]==0x1000b5a1:
                value=bytes(self.uc.mem_read(a[2],6));self.factory_calls.append(value)
                self.uc.mem_write(0x200008cc,value);self.ret()
            else:raise AssertionError(f'Unexpected ICall target {a[1]:#x}')
        elif address==0x6270:
            assert a[0]==0x308
            self.scan_response=bytes(self.uc.mem_read(a[2],a[1]));self.ret()
        elif address==0xc91c:
            assert a[:2]==[0,11]
            self.gap_name=bytes(self.uc.mem_read(a[2],a[1]));self.ret()
        elif address==0x90de:
            table=[]
            for index in range(12):
                value=self.read32(a[1]+index*4);table.append(value)
                if value&255==0xfe:break
            else:raise AssertionError('Missing PIN table terminator')
            self.pin_open_tables.append(table)
            if table[0]&255==4:self.nfc_pin_handle=a[0]
            if table[0]&255==4 and not self.nfc_pins_available:self.ret(0);return
            for value in table[:-1]:
                if value&(1<<23):self.gpio[value&255]=(value>>22)&1
            self.ret(a[0])
        elif address==0x6260:self.posts.append((a[0],a[1]));self.ret()
        elif address==0x6258:self.wait_timeout=a[3];self.wait_mask=a[2];self.ret(0)
        elif address==0xb188:
            self.queued.append(bytes(self.uc.mem_read(a[1],a[2])));self.ret()
        elif address==0xb9f4:
            self.write16(a[3],244);self.ret(0x20007000)
        elif address==0xbf3c:
            self.epd_calls.append(('init',a[0]));self.panel={0:bytearray(),1:bytearray()};self.ret()
        elif address in (0xbe3e,0xbe64):self.plane=int(address==0xbe64);self.last_command=0x26 if self.plane else 0x24;self.ret()
        elif address==0xbe8a:self.panel[self.plane].extend(self.uc.mem_read(a[0],a[1]));self.ret()
        elif address==0xbcc2:self.panel[self.plane].append(a[0]&255);self.ret()
        elif address==0xbf30:self.display_count+=1;self.epd_calls.append(('display',0));self.ret()
        elif address==0xbec2:self.epd_calls.append(('sleep',0));self.ret()
        elif address==0xbf00:self.epd_calls.append(('clear',a[0]));self.ret()
        elif address in (0xb918,0xac60):self.ret()
        else:raise AssertionError(hex(address))

    def configure_legacy_attributes(self):
        golden=(ROOT/'upstream/ihope-golden.bin').read_bytes()
        uuid=bytes.fromhex('00000000000000b000405104f1ff00f0')
        pointer=golden.index(uuid)
        self.uc.mem_write(0x20000b14,struct.pack('<B3xIBxH I',16,pointer,2,0x33,0x200009f8))
        cfg=self.read32(0x200009f4)
        self.write16(cfg,1);self.write8(cfg+2,1)

    def read_version(self,maximum):
        result=self.call(self.read_cb,[1,self.attrs+5*16,SCRATCH,SCRATCH+0x200,0,maximum,0])
        assert result==0 and self.read16(SCRATCH+0x200)==5
        assert bytes(self.uc.mem_read(SCRATCH,5))==bytes([0x10,*map(int,self.audit['version'].split('.')),1])

    def subscribe(self,connection=1):
        self.uc.mem_write(SCRATCH,b'\x01\x00')
        assert self.call(self.write_cb,[connection,self.attrs+3*16,SCRATCH,2,0,0])==0
        self.connection=connection

    def drain(self):
        packets=[]
        while self.queued:
            queued=self.queued.pop(0)
            self.uc.mem_write(SCRATCH,queued)
            before=len(self.notifications)
            result=self.call('ink_notify',[0,len(queued),SCRATCH],stack=0x20001c70)
            assert result==0,f'Notification failed: {result:#x}'
            if len(self.notifications)>before:packets.append(self.notifications[-1][2])
        return packets

    def request(self,opcode,payload=b'',transaction=1,flags=0x10,dispatch=True):
        frame=bytes([opcode,transaction,flags])+payload
        self.uc.mem_write(SCRATCH,frame)
        result=self.call(self.write_cb,[self.connection,self.attrs+2*16,SCRATCH,len(frame),0,0],stack=0x20001c70)
        if not dispatch:return result
        assert result==0,f'ATT write rejected {result:#x} for op {opcode:#x}'
        assert self.call('ink_dispatch',[2])==0
        packets=self.drain()
        assert packets and packets[0][:2]==bytes([opcode,transaction]),(opcode,packets)
        return packets

    def screen(self,color=2,transform=11):
        return bytes([1,0x20,0,color,transform])+struct.pack('<6H',104,212,0,0,104,212)

    def begin(self,data,segments=2,transaction=9,color=2):
        assert self.request(8,self.screen(color),transaction=2)[0][2]==0
        descriptor=bytes([1,1 if color==1 else 2,segments,1])+struct.pack('<4I',len(data),zlib.crc32(data),2756,2756 if segments==2 else 0)
        result=self.request(16,descriptor,transaction=transaction)
        assert result[0][2]==0,result

    def legacy(self,frame):
        self.uc.mem_write(SCRATCH,frame)
        self.call(0xb6c9,[1,0x20000b14,SCRATCH,len(frame),0,0],stack=0x20001c70)
        self.uc.reg_write(UC_ARM_REG_R4,0x200009c8)
        self.uc.reg_write(UC_ARM_REG_R5,0xb8c4)
        self.uc.reg_write(UC_ARM_REG_R6,0x200020d4)
        self.call(0xb845,[1],stop=0xb836)
        queued=self.queued[-1]
        assert len(queued)==2
        self.drain()
        return queued

def main():
    started=time.monotonic();tag=Tag();checks=[]
    assert tag.request(1)[0][3:]==bytes([1,0x10,244,0,237,0]);checks.append('EPD task waits for new event before service registration/hello/version/ATT MTU inference')
    caps=tag.request(2)[0];assert len(caps)==20 and int.from_bytes(caps[4:8],'little')==0x8c07
    info=tag.request(3)[0];assert info[3]==1 and info[7]==1 and info[8:14]==bytes.fromhex('a4da32e854e4')
    assert tag.factory_calls==[bytes.fromhex('e454e832daa4')]
    assert tag.gap_name==b'InkTag_54E4' and tag.scan_response[2:13]==tag.gap_name
    assert info.endswith(tag.gap_name)
    assert tag.request(7)[0][3:]==tag.screen();checks.append('capabilities/identity/screen wire payloads')
    now=1795953600
    ts=struct.pack('<IhB',now,480,1)
    assert tag.request(6,ts)[0][3:]==ts
    tag.write32(0x40092008,65)
    assert struct.unpack('<I',tag.request(5)[0][3:7])[0]==now+65
    assert tag.request(6,struct.pack('<IhB',now,900,0))[0][2]==3
    checks.append('time synchronization/timezone/RTC progression')
    assert tag.request(0x7e)[0][2]==2
    assert tag.request(1,b'x')[0][2]==3
    assert tag.request(1,flags=0x11)[0][2]==3
    assert tag.request(1,flags=0)[0][2]==0
    assert tag.request(8,tag.screen(color=4))[0][2]==10
    assert tag.request(4,transaction=10,dispatch=False)==0
    assert tag.request(7,transaction=11,dispatch=False)==0
    assert tag.request(5,transaction=12,dispatch=False)==0
    assert tag.request(12,b'\x02',transaction=13,dispatch=False)==0
    assert tag.request(2,transaction=14,dispatch=False)==0x11
    for op,tx in [(4,10),(7,11),(5,12),(12,13)]:
        tag.call('ink_dispatch',[2]);assert tag.drain()[0][:3]==bytes([op,tx,0])
    assert len(tag.live_allocations)==2
    checks.append('invalid packets/unsupported capabilities/four concurrent commands/FIFO/backpressure/no node leak')
    black=bytes((i*17+5)&255 for i in range(2756));red=bytes((i*11+23)&255 for i in range(2756));data=black+red
    tag.begin(data)
    for segment_start in (0,2756):
        for offset in range(segment_start,segment_start+2756,237):
            chunk=data[offset:min(offset+237,segment_start+2756)]
            packet=struct.pack('<I',offset)+chunk
            assert tag.request(17,packet,transaction=9)[0][2]==0
            if offset==0:
                before=bytes(tag.panel[0]);assert tag.request(17,packet,transaction=9)[0][2]==0
                assert bytes(tag.panel[0])==before
    assert bytes(tag.panel[0])==black
    assert bytes(tag.panel[1])==bytes(v^255 for v in red)
    assert tag.request(20,transaction=9)[0][3:]==bytes([1,1,9])+struct.pack('<II',5512,5512)
    assert tag.request(18,transaction=9)==[bytes([18,9,0]),bytes([0xe2,0,0,18,9])]
    assert tag.display_count==1
    assert tag.request(18,transaction=9)==[bytes([18,9,0]),bytes([0xe2,0,0,18,9])]
    assert tag.display_count==1;checks.append('5512-byte black/red upload/CRC/plane polarity/duplicate write/commit completion')
    tag.begin(black,segments=1,color=1)
    assert bytes(tag.panel[1])==b'\0'*2756
    assert tag.request(17,struct.pack('<I',1)+b'x',transaction=9)[0][2]==3
    assert tag.request(18,transaction=9)[0][2]==4
    assert tag.request(19,transaction=9)[0][2]==0
    checks.append('mono red-plane clearing/out-of-order/incomplete commit/abort')
    corrupted=Tag();corrupted.begin(black,segments=1,color=1)
    bad=bytes([black[0]^1])+black[1:]
    for offset in range(0,len(bad),237):
        assert corrupted.request(17,struct.pack('<I',offset)+bad[offset:offset+237],transaction=9)[0][2]==0
    assert corrupted.request(18,transaction=9)[0][2]==9
    assert corrupted.display_count==0
    checks.append('CRC mismatch rejects refresh')
    tag.begin(data)
    for offset in range(0,len(data),100):
        end=min(offset+100,len(data),2756 if offset<2756 else len(data))
        if end==offset:continue
        if offset<2756 and end==2756:break
        assert tag.request(17,struct.pack('<I',offset)+data[offset:end],transaction=9)[0][2]==0
    tag.subscribe(2)
    assert tag.request(17,struct.pack('<I',0)+b'x',transaction=9)[0][2]==4
    assert tag.request(4,dispatch=False)==0
    tag.subscribe(3)
    assert len(tag.live_allocations)==2
    assert tag.call('ink_dispatch',[2])==0 and not tag.queued
    checks.append('new CCCD session discards transfer/queued requests without entering legacy parser')
    tag.begin(data)
    tag.write32(0x40092008,200)
    tag.call('ink_dispatch',[0])
    assert tag.request(20,transaction=9)[0][3]==0
    checks.append('inactive transfer timeout/panel sleep')
    assert tag.legacy(bytes([2,1,2]))==bytes([2,0xfc])
    assert tag.legacy(bytes([0,1]))==bytes([0,0])
    assert tag.legacy(bytes([4]))==bytes([4,0])
    assert tag.legacy(bytes([2])+b'legacy-pixels')==bytes([2,0])
    assert tag.legacy(bytes([5]))==bytes([5,0])
    assert tag.legacy(bytes([3]))==bytes([3,0])
    assert tag.legacy(bytes([6]))==bytes([6,0xfd])
    assert tag.legacy(bytes([0,1]))==bytes([0,0])
    assert tag.legacy(bytes([2])+bytes(range(250)))==bytes([2,0])
    assert tag.legacy(bytes([3]))==bytes([3,0])
    assert tag.legacy_calls>=10
    assert tag.read32(0x200021d0)==tag.state
    checks.append('original FFF1 callback/task branches/notification function remain operational')
    assert tag.request(9,b'\x03\x01')[0]==bytes([9,1,0]);assert ('clear',255) in tag.epd_calls
    assert tag.request(9,b'\x02')[0]==bytes([9,1,0])
    assert len(tag.panel[0])==2756 and len(tag.panel[1])==2756
    assert any(v!=255 for v in tag.panel[0]) and any(tag.panel[1])
    assert all((b&r)==r for b,r in zip(tag.panel[0],tag.panel[1]))
    tag.call('ink_event_pend',[0x200009dc,0,1,0xffffffff])
    assert tag.wait_timeout==(60-(now+tag.read32(0x40092008))%60)*100000 and tag.wait_mask==3
    checks.append('native clock bitmap/white clear/EPD-task next-minute deadline')
    # Exercise the original queue retry caller contract: failure retains a
    # packet; a later success sends its identical notification bytes.
    assert tag.request(1,dispatch=False)==0;tag.call('ink_dispatch',[2])
    queued=tag.queued.pop();tag.uc.mem_write(SCRATCH,queued)
    tag.fail_notification=True
    assert tag.call('ink_notify',[0,len(queued),SCRATCH])!=0
    tag.fail_notification=False
    assert tag.call('ink_notify',[0,len(queued),SCRATCH])==0
    assert tag.notifications[-1][2][:3]==bytes([1,1,0])
    checks.append('notification resource failure/same-packet retry')
    for packet in tag.request(4):assert packet[2]==0
    tag.read_version(22)
    assert tag.request(3)[0][2]==2
    tag.read_version(250)
    checks.append('small ATT MTU fails identity explicitly rather than truncating it')
    snapshot={'capabilities':caps.hex(),'deviceInfo':info.hex(),'screen':tag.request(7)[0].hex(),
              'hello':tag.request(1)[0].hex(),'status':tag.request(4)[0].hex()}
    (ROOT/'build/webui-wire-fixture.json').write_text(json.dumps(snapshot,indent=2)+'\n')
    report={'result':'PASS','candidate_sha256':tag.audit['candidate_sha256'],'checks':checks,'checks_count':len(checks),'elapsed_seconds':round(time.monotonic()-started,3),
            'persistent_allocations':list(tag.live_allocations.items()),'peak_heap_bytes':tag.peak_heap_bytes,
            'limitation':'TI BLE scheduler, radio, physical panel and programmer erase behavior are mocked, not hardware validated'}
    (ROOT/'release/emulation-report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
