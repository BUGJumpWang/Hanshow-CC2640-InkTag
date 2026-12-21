import datetime,struct
from firmware_emulation import Tag

def verify_display_scheduling():
    epoch=int(datetime.datetime(2026,11,30,19,20,59,tzinfo=datetime.timezone(datetime.timedelta(hours=8))).timestamp())
    def sync(t,value=epoch):
        assert t.request(6,struct.pack('<IhB',value,480,1))[0][2]==0
    def count(t):
        return t.display_count+sum(name=='clear' for name,value in t.epd_calls)
    edges={n:list(range(4)) for n in range(4)};path=[]
    def visit(node):
        while edges[node]:visit(edges[node].pop())
        path.append(node)
    visit(0);path.reverse();assert len(set(zip(path,path[1:])))==16
    t=Tag();sync(t);t.request(9,bytes([path[0]]));cases=[]
    for index,(source,target) in enumerate(zip(path,path[1:])):
        rtc=index*10;t.write32(0x40092008,rtc);before=count(t);sync(t,epoch+index*60)
        t.call('ink_dispatch',[0]);assert count(t)==before
        t.call('ink_event_pend',[0x200009dc,0,1,0xffffffff])
        if source in (1,2):assert t.wait_timeout==200000
        t.write32(0x40092008,rtc+1);t.call('ink_dispatch',[0]);assert count(t)==before
        payload=bytes([target,1]) if target==3 else bytes([target])
        packets=t.request(9,payload,transaction=index+20)
        assert [p[:3] for p in packets]==[bytes([9,index+20,0]),bytes([0xe2,0,0])]
        assert count(t)==before+1,(source,target,count(t)-before)
        assert t.request(4)[0][4]==target
        t.call('ink_dispatch',[0]);assert count(t)==before+1
        cases.append({'source':source,'target':target,'physical_update_calls':1,'old_page_repainted':False})
    standalone=Tag();sync(standalone);standalone.call('ink_dispatch',[0]);assert count(standalone)==0
    standalone.write32(0x40092008,1);standalone.call('ink_dispatch',[0]);assert count(standalone)==0
    standalone.write32(0x40092008,2);standalone.call('ink_dispatch',[0]);assert count(standalone)==1
    standalone.call('ink_dispatch',[0]);assert count(standalone)==1
    busy=Tag();busy.subscribe(2);assert busy.request(5,transaction=61,dispatch=False)==0
    allocations=dict(busy.live_allocations);busy.call('ink_refresh_led',[0,0])
    assert busy.request(4,transaction=77,dispatch=False)==0
    packets=busy.drain();assert len(packets)==1 and packets[0][:3]==bytes([4,77,0]) and packets[0][5]&1
    for opcode,payload in ((6,struct.pack('<IhB',epoch,480,1)),(8,busy.screen()),(9,bytes([1])),(10,bytes([1])),(16,struct.pack('<BBBBIIII',1,2,2,1,5512,0,2756,2756))):
        assert busy.request(opcode,payload,transaction=78,dispatch=False)==0
        assert busy.drain()==[bytes([opcode,78,5])]
    assert busy.live_allocations==allocations
    busy.call('ink_dispatch',[2]);assert busy.drain()[0][:3]==bytes([5,61,0])
    busy.read_version(22);assert busy.request(4,dispatch=False)==0
    packet=busy.drain()[0];assert len(packet)==19 and packet[5]&1
    busy.call('ink_refresh_led',[0,1]);assert not busy.request(4)[0][5]&1
    assert busy.request(9,bytes([1]))[0][2]==0
    return {'page_transitions':cases,'standalone_sync_delay_seconds':2,'refresh_busy_status':'immediate and session-bound','refresh_time_profile_mode_action_image_begin':'immediate not-queued BUSY','small_mtu_status':'PASS','queued_request_preserved':True}

if __name__=='__main__':
    import json
    print(json.dumps(verify_display_scheduling(),indent=2))
