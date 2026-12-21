// ==UserScript==
// @name         Ink-Tag CC2640R2F 主控名称
// @namespace    local.inktag.stellar-m3n
// @version      0.1.0
// @description  仅在实际身份为 cc2640r2_stellar_m3n 时显示 CC2640R2F；不发送蓝牙命令。
// @match        https://solar2ain.github.io/ink-tag/*
// @run-at       document-start
// @grant        none
// @sandbox      raw
// @license      AGPL-3.0-only
// ==/UserScript==
(() => {
  'use strict';
  const key=Symbol.for('inktag.cc2640r2f.label.v1');
  if(globalThis[key] || !globalThis.BluetoothRemoteGATTCharacteristic)return;
  const proto=BluetoothRemoteGATTCharacteristic.prototype,originalAdd=proto.addEventListener;
  const watched=new WeakSet(),devices=new WeakSet(),changed=new Map();
  let current=null,identity='',enabled=true,pending=false,observer=null;
  const restore=()=>{for(const [node,text] of changed){if(node.isConnected && node.textContent==='CC2640R2F')node.textContent=text}changed.clear()};
  const paint=()=>{
    pending=false;
    if(!enabled || identity!=='cc2640r2_stellar_m3n' || !current?.gatt?.connected){restore();return}
    for(const node of changed.keys())if(!node.isConnected)changed.delete(node);
    for(const label of document.querySelectorAll('dt')){
      if(!['主控','设备主控','MCU'].includes(label.textContent.trim()))continue;
      const value=label.nextElementSibling;
      if(!value || value.tagName!=='DD' || value.textContent.trim()!=='--')continue;
      changed.set(value,value.textContent);value.textContent='CC2640R2F';
    }
  };
  const schedule=()=>{if(!pending){pending=true;queueMicrotask(paint)}};
  const receive=(characteristic,event)=>{
    if(!enabled)return;
    const value=event.target.value;if(!value || value.byteLength<26)return;
    const data=new Uint8Array(value.buffer,value.byteOffset,value.byteLength);
    if(data[0]!==3 || !data[1] || data[2]!==0 || data[3]!==1 || data.length!==26+data[4]+data[5])return;
    const device=characteristic.service?.device;if(!device)return;
    const id=new TextDecoder().decode(data.subarray(26,26+data[4]));
    if(current!==device || identity!==id)restore();
    current=device;identity=id;
    if(!devices.has(device)){
      devices.add(device);device.addEventListener('gattserverdisconnected',()=>{if(current===device){current=null;identity='';schedule()}});
    }
    schedule();
  };
  function patchedAdd(type,listener,options){
    if(enabled && type==='characteristicvaluechanged' && String(this.uuid).toLowerCase()==='62750002-d828-918d-fb46-b6c11c675aec' && !watched.has(this)){
      watched.add(this);const characteristic=this;
      originalAdd.call(this,type,event=>receive(characteristic,event));
    }
    return originalAdd.call(this,type,listener,options);
  }
  proto.addEventListener=patchedAdd;
  const observe=()=>{if(!enabled || observer)return;observer=new MutationObserver(schedule);observer.observe(document.documentElement,{childList:true,subtree:true,characterData:true});schedule()};
  if(document.documentElement)observe();else document.addEventListener('DOMContentLoaded',observe,{once:true});
  globalThis[key]={stop(){enabled=false;if(proto.addEventListener===patchedAdd)proto.addEventListener=originalAdd;observer?.disconnect();restore()}};
})();
