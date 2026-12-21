import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { createInterface } from 'node:readline'
import { readFileSync, writeFileSync } from 'node:fs'
import { ExtractedInkTagClient, emulatedStore } from '../build/frontend-webui/extracted-client.ts'
import { verifyNfcBackupHelper } from './nfc_helper_harness.mjs'
import { verifyClockHelper } from './clock_helper_harness.mjs'
import { verifyMcuLabel } from './mcu_label_harness.mjs'

globalThis.window=globalThis
const python=spawn('python',['-u','tests/protocol_bridge.py'],{stdio:['pipe','pipe','inherit']})
const pending=new Map()
let sequence=0,writes=0,displayCount=0
createInterface({input:python.stdout}).on('line',line=>{
  const response=JSON.parse(line),request=pending.get(response.id)
  if(response.display_count!==undefined)displayCount=response.display_count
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
  assert.equal(emulatedStore.deviceName,'InkTag_54E4')
  assert.equal(emulatedStore.capabilities.led,'rgb')
  assert.equal(emulatedStore.settingsCapabilities.statusLedSettings,true)
  await Promise.all([client.syncTime(),client.initializeV2Details(client.v2Capabilities)])
  assert.equal(client.detailsIncomplete,false)
  assert.equal(emulatedStore.telemetry.voltage,3)
  assert.equal(emulatedStore.telemetry.temperature,24)
  assert.equal(emulatedStore.telemetry.mcuTemperature,24)
  assert.equal(emulatedStore.telemetry.panelTemperature,null)
  assert.deepEqual(await client.listTests(),[1,2,5])
  await client.setLedSettings({policy:'off'})
  assert.deepEqual(emulatedStore.reportedLed,{policy:'off'})
  for(const mask of [1,2,4,7,0])await client.testLed(mask)
  await client.locateDevice()
  await client.stopLocateDevice()
  await client.setLedSettings({policy:'all'})
  await client.requestNfcStatus()
  assert.equal(emulatedStore.capabilities.nfc,'hardware')
  assert.equal(emulatedStore.nfcCapabilities.flags,0x79)
  assert.equal(emulatedStore.nfcCapabilities.maxUidBytes,7)
  assert.ok(emulatedStore.logs.some(log=>JSON.stringify(log).includes('uid=05112233445566')))
  assert.equal(emulatedStore.nfcCapabilities.maxNdefBytes,192)
  assert.equal(emulatedStore.nfcCapabilities.commandMask,0x1b1e)
  await client.requestNfcStatus(true)
  assert.equal((await client.writeNfcWebLink('https://example.org/ink-tag/')).status,'written')
  await client.requestNfcStatus(true)
  await assert.rejects(client.writeNfcWebLink('https://example.org/?auth=secret'),/控制凭据/)
  assert.equal(emulatedStore.screen.driver,0x20)
  const settings=await client.getDisplaySettings()
  assert.equal(settings.supported,false)
  await client.runV2DisplayWork(3,new Uint8Array([1]))
  let beforeDisplay=displayCount
  await client.syncTime(2)
  assert.equal(displayCount,beforeDisplay+1,'SET_TIME/idle/mode must produce one clock refresh')
  beforeDisplay=displayCount
  await client.syncTime(1)
  assert.equal(displayCount,beforeDisplay+1,'Clock to calendar must not redraw the old clock')
  beforeDisplay=displayCount
  await client.syncTime(2)
  assert.equal(displayCount,beforeDisplay+1,'Calendar to clock must not redraw the old calendar')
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
  const helperCheck=await verifyNfcBackupHelper(exchange)
  const clockHelperCheck=await verifyClockHelper(exchange)
  const mcuLabelCheck=await verifyMcuLabel(exchange)
  const audit=JSON.parse(readFileSync(new URL('../release/audit.json',import.meta.url)))
  const report={result:'PASS',candidate_sha256:audit.candidate_sha256,source:'26 actual WebUI client methods and actual unknown-board LED resolver talking to compiled Cortex-M3 firmware',
    checks:['HELLO and complete core initialization','concurrent background time sync and detail reads; actual status/source decoders store 3.000 V and 24 C die temperature',
      'original display-settings decoder','actual RGB capability resolver and LED off/all settings',
      'original listTests/testLed/locateDevice/stopLocateDevice methods',
      'original NFC capabilities/status/NDEF decoders and writeNfcWebLink method; RF EEPROM provisioning only on explicit valid NDEF write','clear with WebUI extra argument and COMPLETE event',
      'actual syncTime/runV2DisplayWork with a real EPD idle dispatch between each wire request: one target update for clock/calendar in both directions',
      '24 real upload chunks via original writeV2TransferChunk and commitV2Transfer',
      'all request flags carry original release-v1 tag 0x10','no unmatched pending requests/completions or warning/error logs',helperCheck.check,clockHelperCheck.check,mcuLabelCheck.check],
    requests:writes,maintenance_requests:helperCheck.requests,clock_maintenance_requests:clockHelperCheck.requests,mcu_label_identity_requests:mcuLabelCheck.requests,limitation:'BLE characteristic, unknown-board lookup, UI store and physical hardware are test doubles'}
  writeFileSync(new URL('../release/webui-client-integration-report.json',import.meta.url),JSON.stringify(report,null,2)+'\n')
  console.log(JSON.stringify(report,null,2))
}finally{
  python.stdin.end()
  await new Promise(resolve=>python.once('close',resolve))
  for(const request of client.v2Pending.values())clearTimeout(request.timer)
  for(const request of client.v2Completions.values())clearTimeout(request.timer)
}
