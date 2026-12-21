import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { createInterface } from 'node:readline'
import { readFileSync, writeFileSync } from 'node:fs'
import { ExtractedInkTagClient, emulatedStore } from '../build/frontend-webui/extracted-client.ts'

globalThis.window=globalThis
const python=spawn('python',['-u','tests/protocol_bridge.py'],{stdio:['pipe','pipe','inherit']})
const pending=new Map()
let sequence=0,writes=0
createInterface({input:python.stdout}).on('line',line=>{
  const response=JSON.parse(line),request=pending.get(response.id)
  pending.delete(response.id)
  if(!request)throw new Error('Unexpected bridge response')
  if(response.error)request.reject(new Error(response.error));else request.resolve(response.packets)
})
python.on('exit',code=>{if(code)for(const request of pending.values())request.reject(new Error(`Bridge exited: ${code}`))})
const exchange=(frame)=>new Promise((resolve,reject)=>{
  const id=++sequence;pending.set(id,{resolve,reject})
  python.stdin.write(JSON.stringify({id,frame:Buffer.from(frame).toString('hex')})+'\n')
})
let client
const characteristic={
  properties:{writeWithoutResponse:true,write:true},
  async writeValueWithResponse(frame){
    assert.equal(frame[2],0x10,'Use actual release-v1 request tag')
    writes++
    const replies=await exchange(frame)
    for(const reply of replies)client.handleV2Notification(Uint8Array.from(Buffer.from(reply,'hex')))
  },
  async writeValueWithoutResponse(frame){return this.writeValueWithResponse(frame)},
}
client=new ExtractedInkTagClient(characteristic)
try{
  await client.initializeV2Core()
  assert.equal(client.imageMtu,244)
  assert.equal(emulatedStore.boardId,'cc2640r2_stellar_m3n')
  assert.equal(emulatedStore.capabilities.ota,'none')
  await Promise.all([client.syncTime(),client.initializeV2Details(client.v2Capabilities)])
  assert.equal(client.detailsIncomplete,false)
  assert.equal(emulatedStore.screen.driver,0x20)
  const settings=await client.getDisplaySettings()
  assert.equal(settings.supported,false)
  await client.runV2DisplayWork(3,new Uint8Array([1]))
  await client.syncTime(2)
  await client.syncTime(1)
  const fixture=JSON.parse(readFileSync(new URL('../build/frontend-image-fixture.json',import.meta.url)))
  const transaction=client.nextV2Transaction()
  await client.requestV2(16,Uint8Array.from(Buffer.from(fixture.begin,'hex')),0,10000,transaction)
  for(const chunkHex of fixture.chunks){
    const chunk=Uint8Array.from(Buffer.from(chunkHex,'hex'))
    const offset=new DataView(chunk.buffer).getUint32(0,true)
    await client.writeV2TransferChunk(transaction,1,5512,offset,chunk.subarray(4))
  }
  const completion=client.waitForV2Completion(transaction,18)
  await client.commitV2Transfer(transaction,1,5512,completion)
  await completion
  assert.equal(client.v2Pending.size,0)
  assert.equal(client.v2Completions.size,0)
  assert.equal(pending.size,0)
  assert.ok(!emulatedStore.logs.some(log=>log.kind==='error' || log.kind==='warning'))
  const report={result:'PASS',source:'17 actual WebUI client methods (verbatim) talking to compiled Cortex-M3 firmware',
    checks:['HELLO and complete core initialization','concurrent background time sync and detail reads',
      'original display-settings decoder','clear with WebUI extra argument and COMPLETE event',
      'native clock/calendar via original syncTime/runV2DisplayWork',
      '24 real upload chunks via original writeV2TransferChunk and commitV2Transfer',
      'all request flags carry original release-v1 tag 0x10','no unmatched pending requests/completions or warning/error logs'],
    requests:writes,limitation:'BLE characteristic, unknown-board lookup, UI store and physical hardware are test doubles'}
  writeFileSync(new URL('../release/webui-client-integration-report.json',import.meta.url),JSON.stringify(report,null,2)+'\n')
  console.log(JSON.stringify(report,null,2))
}finally{
  python.stdin.end()
  await new Promise(resolve=>python.once('close',resolve))
  for(const request of client.v2Pending.values())clearTimeout(request.timer)
  for(const request of client.v2Completions.values())clearTimeout(request.timer)
}
