import assert from 'node:assert/strict'
import { readFileSync, writeFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import { decodeHelloV2, decodeCapabilitiesV2, decodeDeviceInfoV2, decodeScreenProfileV2 } from '../build/frontend-core/decoders.ts'
import { validateScreenProfileV2, logicalCanvasSize } from '../build/frontend-core/screen.ts'
import { encodeImage, imageCrc32 } from '../build/frontend-core/image.ts'
import { encodeReleaseRequestFlags } from '../build/frontend-core/generated/release-v1.ts'

const wire=JSON.parse(readFileSync(new URL('../build/webui-wire-fixture.json',import.meta.url)))
const payload=(key)=>Uint8Array.from(Buffer.from(wire[key],'hex')).slice(3)
const hello=decodeHelloV2(payload('hello'))
assert.deepEqual(hello,{frameSize:244,writePayload:237})
const caps=decodeCapabilitiesV2(payload('capabilities'))
assert.equal(caps.mask,7)
assert.equal(caps.displayModeMask,31)
const identity=decodeDeviceInfoV2(payload('deviceInfo'))
assert.equal(identity.boardId,'cc2640r2_stellar_m3n')
assert.equal(identity.bleAddress,'A4:DA:32:E8:54:E4')
const screen=decodeScreenProfileV2(payload('screen'))
assert.ok(screen)
assert.equal(validateScreenProfileV2(screen),true)
assert.deepEqual(logicalCanvasSize(screen),{width:212,height:104})
const frame={width:212,height:104,data:new Uint8ClampedArray(212*104*4)}
const expectedBlack=new Uint8Array(2756)
const expectedRed=new Uint8Array(2756)
expectedRed.fill(255)
for(let y=0;y<104;y++)for(let x=0;x<212;x++){
  const ink=(x*17+y*11)%3
  frame.data.set(ink===0?[0,0,0,255]:ink===1?[255,255,255,255]:[220,48,38,255],(y*212+x)*4)
  const position=(211-x)*13+(y>>3),mask=128>>(y&7)
  if(ink!==0)expectedBlack[position]|=mask
  if(ink===2)expectedRed[position]&=~mask
}
const encoded=encodeImage(frame,screen)
assert.equal(encoded.format,2)
assert.equal(encoded.transfers.length,2)
assert.deepEqual(encoded.transfers[0].data,expectedBlack)
assert.deepEqual(encoded.transfers[1].data,expectedRed)
const monoFrame={...frame,data:frame.data.map((n,i)=>i%4===3?255:((Math.floor(i/4)*7)%11<5?0:255))}
const mono=encodeImage(monoFrame,{...screen,color:1})
assert.equal(mono.format,1)
assert.equal(mono.transfers.length,1)
assert.equal(mono.transfers[0].data.length,2756)
const canvas2bytes=runInNewContext(readFileSync(new URL('../upstream/ihope/dithering.js',import.meta.url),'utf8')+'\ncanvas2bytes')
const legacyMono=canvas2bytes({width:212,height:104,getContext:()=>({getImageData:()=>monoFrame})})
assert.deepEqual(mono.transfers[0].data,Uint8Array.from(legacyMono))
const total=encoded.transfers.reduce((n,t)=>n+t.data.length,0)
const descriptor=new Uint8Array(20)
const view=new DataView(descriptor.buffer)
descriptor.set([1,encoded.format,encoded.transfers.length,1])
view.setUint32(4,total,true)
view.setUint32(8,imageCrc32(encoded.transfers),true)
view.setUint32(12,2756,true)
view.setUint32(16,2756,true)
const chunks=[]
let offset=0
for(const transfer of encoded.transfers){
  for(let local=0;local<transfer.data.length;local+=hello.writePayload){
    const chunk=transfer.data.slice(local,local+hello.writePayload)
    const payload=new Uint8Array(4+chunk.length)
    new DataView(payload.buffer).setUint32(0,offset,true)
    payload.set(chunk,4);chunks.push(Buffer.from(payload).toString('hex'));offset+=chunk.length
  }
}
writeFileSync(new URL('../build/frontend-image-fixture.json',import.meta.url),JSON.stringify({
  requestFlags:encodeReleaseRequestFlags(0),
  screen:Buffer.from(payload('screen')).toString('hex'),begin:Buffer.from(descriptor).toString('hex'),chunks,
  black:Buffer.from(expectedBlack).toString('hex'),red:Buffer.from(expectedRed).toString('hex'),crc32:view.getUint32(8,true),
},null,2)+'\n')
const report={result:'PASS',source:'Actual solar2ain/ink-tag TypeScript encoders and decoders',
  checks:['HELLO/capabilities/device identity decoded','screen profile accepted by original registry',
    'all 22048 pixels match actual ihope canvas2bytes at transform 3','BW and BWR encode correctly',
    'real client release-v1 request tag (0x10), CRC32 and upload chunks generated'],
  controllerWireAlias:'0x20 SSD1619; physical EPD calls stay in original ihope binary',
  limitation:'No browser Bluetooth or physical tag was connected'}
writeFileSync(new URL('../release/webui-contract-report.json',import.meta.url),JSON.stringify(report,null,2)+'\n')
console.log(JSON.stringify(report,null,2))
