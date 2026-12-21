from pathlib import Path

def read_hex(path):
    memory = {}
    base = 0
    ended = False
    for number, line in enumerate(Path(path).read_text(encoding='ascii').splitlines(), 1):
        if not line.strip():
            continue
        if ended or not line.startswith(':'):
            raise ValueError(f'Bad HEX record at line {number}')
        data = bytes.fromhex(line[1:])
        if len(data) != data[0] + 5 or sum(data) & 255:
            raise ValueError(f'HEX checksum/length at line {number}')
        count, kind = data[0], data[3]
        address = int.from_bytes(data[1:3], 'big')
        payload = data[4:4+count]
        if kind == 0:
            for offset, value in enumerate(payload):
                absolute = base + address + offset
                if absolute in memory:
                    raise ValueError(f'Duplicate address {absolute:#x}')
                memory[absolute] = value
        elif kind == 4 and count == 2:
            base = int.from_bytes(payload,'big') << 16
        elif kind == 2 and count == 2:
            base = int.from_bytes(payload,'big') << 4
        elif kind == 1 and count == 0:
            ended = True
        elif kind not in (3,5):
            raise ValueError(f'Unsupported HEX record {kind}')
    if not ended:
        raise ValueError('Missing EOF')
    return memory

def record(address,kind,payload):
    data = bytes([len(payload)]) + address.to_bytes(2,'big') + bytes([kind]) + bytes(payload)
    return ':' + (data + bytes([(-sum(data)) & 255])).hex().upper()

def write_hex(path,memory):
    lines=[]
    keys=sorted(memory)
    index=0
    high=None
    while index<len(keys):
        address=keys[index]
        if address >> 16 != high:
            high=address >> 16
            lines.append(record(0,4,high.to_bytes(2,'big')))
        chunk=[]
        while index<len(keys) and keys[index]==address+len(chunk) and len(chunk)<16 and keys[index]>>16==high:
            chunk.append(memory[keys[index]])
            index+=1
        lines.append(record(address & 65535,0,chunk))
    lines.append(record(0,1,b''))
    Path(path).write_text('\n'.join(lines)+'\n',encoding='ascii')

def thumb_bl(source,target):
    offset=(target & ~1)-(source+4)
    if offset & 1 or not -(1<<24)<=offset<(1<<24):
        raise ValueError('Thumb branch range/alignment')
    value=offset & 0x1ffffff
    sign=(value>>24)&1
    i1=(value>>23)&1
    i2=(value>>22)&1
    j1=(~(i1 ^ sign))&1
    j2=(~(i2 ^ sign))&1
    first=0xf000 | (sign<<10) | ((value>>12)&0x3ff)
    second=0xd000 | (j1<<13) | (j2<<11) | ((value>>1)&0x7ff)
    return first.to_bytes(2,'little')+second.to_bytes(2,'little')
