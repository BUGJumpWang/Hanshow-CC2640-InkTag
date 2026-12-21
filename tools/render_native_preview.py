from pathlib import Path
import sys,struct,zlib,json,datetime,hashlib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
from firmware_emulation import Tag

def rgb_pixels(tag):
    black,red=tag.panel[0],tag.panel[1]
    assert len(black)==len(red)==2756
    pixels=[]
    for y in range(104):
        for x in range(212):
            at=x*13+y//8;mask=128>>(y%8)
            b=not(black[at]&mask);r=bool(red[at]&mask)
            assert not(b and r),'Overlapping pigments'
            pixels.append((218,43,36) if r else (15,15,15) if b else (235,233,224))
    return pixels

def png(path,pixels,width=212,height=104,scale=4):
    def chunk(name,data):return struct.pack('>I',len(data))+name+data+struct.pack('>I',zlib.crc32(name+data))
    raw=bytearray()
    for y in range(height):
        row=b''.join(bytes(pixels[y*width+x])*scale for x in range(width))
        for _ in range(scale):raw.extend(b'\x00'+row)
    data=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width*scale,height*scale,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(raw,9))+chunk(b'IEND',b'')
    path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)

def render(tag,mode):
    assert tag.request(9,bytes([mode]))[0][2]==0
    return rgb_pixels(tag)

def main():
    tag=Tag();stamp=int(datetime.datetime(2026,9,20,6,28,tzinfo=datetime.timezone.utc).timestamp())
    assert tag.request(6,struct.pack('<IhB',stamp,480,1))[0][2]==0
    for mode,name in [(2,'clock'),(1,'calendar')]:
        pixels=render(tag,mode);png(ROOT/'docs/previews'/f'{name}.png',pixels)
        png(ROOT/'docs/previews'/f'{name}-native.png',pixels,scale=1)
        print(name,'black',sum(p==(15,15,15) for p in pixels),'red',sum(p==(218,43,36) for p in pixels))

if __name__=='__main__':main()
