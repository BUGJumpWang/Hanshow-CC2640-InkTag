import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import vm from 'node:vm'
export async function verifyNfcBackupHelper(exchange){
 const nodes=new Map(),sent=[],listeners=new Map();let savedBlob=null
 const node=id=>{if(!nodes.has(id))nodes.set(id,{disabled:true,textContent:'',files:[]});return nodes.get(id)}
 const characteristic={
  addEventListener(name,callback){listeners.set(name,callback)},
  async startNotifications(){},
  async writeValueWithResponse(frame){
   sent.push(Uint8Array.from(frame));const replies=await exchange(frame)
   for(const reply of replies){const value=Uint8Array.from(Buffer.from(reply,'hex'));listeners.get('characteristicvaluechanged')({target:{value:new DataView(value.buffer)}})}
  },
 }
 let disconnected
 const device={name:'InkTag_54E4',addEventListener(name,callback){if(name==='gattserverdisconnected')disconnected=callback},
  gatt:{connected:false,async connect(){this.connected=true;return {async getPrimaryService(){return {async getCharacteristic(uuid){return uuid.startsWith('62750003')?{async readValue(){return new DataView(Uint8Array.from([0x10,0,1,3,1]).buffer)}}:characteristic}}}}},disconnect(){this.connected=false;disconnected?.()}},
 }
 const context=vm.createContext({navigator:{bluetooth:{async requestDevice(){return device}}},
  document:{getElementById:node,createElement(){return {click(){},href:'',download:''}}},
  URL:{createObjectURL(blob){savedBlob=blob;return 'blob:local-test'},revokeObjectURL(){}},
  Blob,setTimeout,clearTimeout,console,
 })
 const html=readFileSync(new URL('../tools/nfc-config-backup.html',import.meta.url),'utf8'),script=html.match(/<script>([\s\S]*?)<\/script>/)[1]
 vm.runInContext(script,context,{filename:'nfc-config-backup.html'})
 await node('connect').onclick();assert.equal(device.gatt.connected,true);assert.equal(node('backup').disabled,false)
 const before=JSON.parse(node('log').textContent);assert.notEqual(before.currentRf,before.originalRf)
 await node('enable').onclick();assert.match(node('log').textContent,/已启用默认网页 NDEF/)
 assert.equal(sent.filter(frame=>frame[0]===0x2b).length,1)
 await node('backup').onclick();const backup=JSON.parse(await savedBlob.text())
 assert.equal(backup.uid,'05112233445566');assert.equal(backup.format,'StellarM3N-FM11NC08S-RF-v1')
 node('file').files=[{async text(){return JSON.stringify({...backup,uid:'00000000000000'})}}]
 await node('restore').onclick();assert.match(node('log').textContent,/UID 不匹配/)
 assert.equal(sent.filter(frame=>frame[0]===0x7d&&frame.length>3).length,0)
 node('file').files=[{async text(){return JSON.stringify(backup)}}]
 await node('restore').onclick();assert.match(node('log').textContent,/已恢复 RF 页/)
 const restored=JSON.parse(node('log').textContent.split('\n已恢复')[0])
 assert.equal(restored.currentRf,backup.originalRf);assert.equal(restored.energyReadOnly,backup.energyReadOnly)
 assert.equal(restored.ready,false);assert.equal(sent.filter(frame=>frame[0]===0x7d&&frame.length>3).length,1)
 node('disconnect').onclick();assert.equal(device.gatt.connected,false);assert.equal(node('backup').disabled,true)
 return {check:'actual local backup HTML script, JSON download, default NDEF provisioning, wrong-UID refusal and UID-bound RF restore against compiled firmware; DOM/Web Bluetooth transport mocked',requests:sent.length}
}
