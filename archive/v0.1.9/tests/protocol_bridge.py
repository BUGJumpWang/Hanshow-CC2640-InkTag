import json, sys
from firmware_emulation import Tag
tag=Tag()
for line in sys.stdin:
    request=json.loads(line)
    try:
        frame=bytes.fromhex(request['frame'])
        packets=tag.request(frame[0],frame[3:],transaction=frame[1],flags=frame[2])
        tag.call('ink_dispatch',[0])
        response={'id':request['id'],'packets':[packet.hex() for packet in packets],'display_count':tag.display_count}
    except Exception as exc:
        response={'id':request['id'],'error':str(exc)}
    print(json.dumps(response),flush=True)
