import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'
import { stripTypeScriptTypes } from 'node:module'

export async function verifyMcuLabel(exchange){
  const original=readFileSync(new URL('../upstream/ink-tag/webui/src/protocol/boards.ts',import.meta.url),'utf8')
  const added="  if (identity === 'cc2640r2_stellar_m3n') return 'CC2640R2F'\n"
  const anchor='  const identity = boardDisplayName(firmwareIdentity)\n'
  assert.equal(original.split(anchor).length,2)
  const patch=readFileSync(new URL('../tools/webui-cc2640r2f.patch',import.meta.url),'utf8')
  assert.deepEqual(patch.split('\n').filter(s=>s.startsWith('+')&&!s.startsWith('+++')),[`+${added.trimEnd()}`])
  const patched=original.replace(anchor,anchor+added)
  const functions=source=>stripTypeScriptTypes(['canonicalBoardId','boardDisplayName','mcuDisplayName'].map(name=>{
    const re=new RegExp('^export function '+name+'\\([\\s\\S]*?^}', 'm')
    const result=source.match(re);assert.ok(result,name);return result[0].replace('export ','')
  }).join('\n'))
  const context=vm.createContext({})
  const before=vm.runInContext("const boardNames={};\n"+functions(original)+'\nmcuDisplayName',context)
  const after=vm.runInNewContext("const boardNames={};\n"+functions(patched)+'\nmcuDisplayName')
  assert.equal(before('cc2640r2_stellar_m3n'),'--')
  assert.equal(after(' CC2640R2_STELLAR_M3N '),'CC2640R2F')
  for(const id of ['nrf52832_priceetag','gr551x_zkc42v','gr5331_zkc21v','unknown_board'])assert.equal(after(id),before(id))
  const source=readFileSync(new URL('../tools/inktag-cc2640-label.user.js',import.meta.url),'utf8')
  let bleOperations=0,applicationEvents=0
  class Characteristic extends EventTarget {
    constructor(device,uuid='62750002-d828-918d-fb46-b6c11c675aec'){super();this.service={device};this.uuid=uuid}
    writeValueWithResponse(){bleOperations++;throw Error('Label script must never write BLE')}
    writeValueWithoutResponse(){bleOperations++;throw Error('Label script must never write BLE')}
    readValue(){bleOperations++;throw Error('Label script must never request BLE')}
  }
  class Device extends EventTarget {constructor(){super();this.gatt={connected:true}}}
  const values=[{tagName:'DD',textContent:'--',isConnected:true},{tagName:'DD',textContent:'--',isConnected:true},{tagName:'DD',textContent:'unchanged',isConnected:true}]
  const labels=values.map((nextElementSibling,index)=>({textContent:['主控','设备主控','屏幕'][index],nextElementSibling}))
  const observers=[]
  class Observer {constructor(callback){this.callback=callback;observers.push(this)}observe(){}disconnect(){}}
  const document={documentElement:{},querySelectorAll(selector){assert.equal(selector,'dt');return labels}}
  const originalAdd=Characteristic.prototype.addEventListener
  const sandbox=vm.createContext({BluetoothRemoteGATTCharacteristic:Characteristic,MutationObserver:Observer,document,queueMicrotask,TextDecoder})
  vm.runInContext(source,sandbox)
  const device=new Device(),characteristic=new Characteristic(device)
  characteristic.addEventListener('characteristicvaluechanged',()=>applicationEvents++)
  const info=Buffer.from((await exchange(Uint8Array.from([3,87,0x10])))[0],'hex')
  const send=async(data,c=characteristic)=>{c.value=new DataView(data.buffer,data.byteOffset,data.byteLength);c.dispatchEvent(new Event('characteristicvaluechanged'));await Promise.resolve();await Promise.resolve()}
  await send(info);assert.deepEqual(values.map(v=>v.textContent),['CC2640R2F','CC2640R2F','unchanged'])
  values[0].textContent='--';observers[0].callback();await Promise.resolve();assert.equal(values[0].textContent,'CC2640R2F')
  await send(info);await send(Uint8Array.from([3,1,0]));assert.equal(values[0].textContent,'CC2640R2F')
  const unknown=new TextEncoder().encode('nrf52832_priceetag'),name=info.subarray(26+info[4])
  const other=Buffer.concat([info.subarray(0,26),unknown,name]);other[4]=unknown.length
  await send(other);assert.equal(values[0].textContent,'--')
  await send(info);assert.equal(values[0].textContent,'CC2640R2F')
  device.gatt.connected=false;device.dispatchEvent(new Event('gattserverdisconnected'));await Promise.resolve();assert.equal(values[0].textContent,'--')
  const unrelated=new Characteristic(new Device(),'fff1');unrelated.addEventListener('characteristicvaluechanged',()=>{});await send(info,unrelated);assert.equal(values[0].textContent,'--')
  vm.runInContext("globalThis[Symbol.for('inktag.cc2640r2f.label.v1')].stop()",sandbox)
  assert.equal(Characteristic.prototype.addEventListener,originalAdd)
  assert.equal(bleOperations,0);assert.equal(applicationEvents,5)
  return {requests:1,check:'MCU source patch changes one presentation line only; actual userscript uses compiled identity notifications, survives DOM rerenders, restores on other boards/disconnect, leaves application listeners intact and sends no BLE request'}
}
