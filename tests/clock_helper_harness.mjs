import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import vm from 'node:vm'
export async function verifyClockHelper(exchange){
 const nodes=new Map(),sent=[],listeners=new Map();let disconnected
 const node=id=>{if(!nodes.has(id))nodes.set(id,{disabled:true,textContent:''});return nodes.get(id)}
 const characteristic={addEventListener(name,callback){listeners.set(name,callback)},async startNotifications(){},async writeValueWithResponse(frame){
  sent.push(Uint8Array.from(frame));const replies=await exchange(frame)
  for(const reply of replies){const data=Uint8Array.from(Buffer.from(reply,'hex'));listeners.get('characteristicvaluechanged')({target:{value:new DataView(data.buffer)}})}
 }}
 const audit=JSON.parse(readFileSync(new URL('../release/audit.json',import.meta.url)))
 const bytes=[0x10,...audit.version.split('.').map(Number),1]
 const device={name:'InkTag_54E4',addEventListener(name,callback){if(name==='gattserverdisconnected')disconnected=callback},gatt:{connected:false,
  async connect(){this.connected=true;return {async getPrimaryService(){return {async getCharacteristic(uuid){return uuid.startsWith('62750003')?{async readValue(){return new DataView(Uint8Array.from(bytes).buffer)}}:characteristic}}}}},
  disconnect(){this.connected=false;disconnected?.()}
 }}
 const context=vm.createContext({navigator:{bluetooth:{async requestDevice(){return device}}},document:{getElementById:node},setTimeout,clearTimeout,console})
 const html=readFileSync(new URL('../tools/clock-refresh-test.html',import.meta.url),'utf8')
 vm.runInContext(html.slice(html.indexOf('<script>')+8,html.indexOf('</script>')),context,{filename:'clock-refresh-test.html'})
 await node('connect').onclick();assert.equal(device.gatt.connected,true);assert.equal(node('read').disabled,false)
 assert.equal(JSON.parse(node('log').textContent).partialLimit,0)
 for(const [id,enabled,limit] of [['full',false,0],['one',true,1],['five',true,5],['continuous',true,0]]){
  await node(id).onclick();const value=JSON.parse(node('log').textContent)
  assert.equal(value.enabled,enabled);assert.equal(value.partialLimit,limit);assert.equal(value.continuous,enabled&&limit===0);assert.equal(value.partialCount,0);assert.equal(value.baselineValid,false)
 }
 await node('read').onclick();assert.equal(sent.length,6)
 assert.ok(sent.every(frame=>frame[0]===0x7c&&frame[2]===0x10),'Helper must not initialize NFC or invoke unrelated commands')
 node('disconnect').onclick();assert.equal(device.gatt.connected,false);assert.equal(node('read').disabled,true)
 await node('one').onclick();assert.match(node('log').textContent,/请先连接/)
 bytes[3]=9;await node('connect').onclick();assert.equal(device.gatt.connected,false);assert.match(node('log').textContent,/需要本项目 v0.1.10/);assert.equal(sent.length,6)
 return {check:'actual clock experiment HTML defaults to continuous, queries/sets full-only, continuous and one/five comparison limits, against compiled firmware and rejects older firmware before sending maintenance, preserves release-v1 flags and sends no NFC command; DOM/Bluetooth mocked',requests:sent.length}
}
