import assert from "node:assert/strict";
import {StationListener} from "../app/static/station-listener.js";
class Audio extends EventTarget{
  hidden=true;src="";paused=true;ended=false;error=null;loads=0;plays=0;
  pause(){this.paused=true;}
  load(){this.loads++;}
  removeAttribute(){this.src="";}
  async play(){this.plays++;this.paused=false;}
}
let now=0,seq=0,queued=new Map();
const audio=new Audio();let station={active:true,id:"one",url:"/stream/one"};
const trace=[];
const listener=new StationListener(audio,{station:()=>station,onState:x=>trace.push(x),now:()=>now,setTimer:(fn,ms)=>{const id=++seq;queued.set(id,{fn,ms});return id;},clearTimer:id=>queued.delete(id)});
await listener.start();assert.equal(audio.src,"/stream/one");
audio.dispatchEvent(new Event("playing"));assert.equal(queued.size,0);
audio.error={code:2};audio.dispatchEvent(new Event("error"));
assert.equal(queued.size,1);
let first=[...queued.values()][0];queued.clear();now+=first.ms;first.fn();await Promise.resolve();
assert.equal(audio.plays,2);assert.equal(audio.src,"/stream/one");assert.equal(listener.attempt,1);
audio.error=null;audio.dispatchEvent(new Event("playing"));audio.dispatchEvent(new Event("timeupdate"));assert.equal(listener.attempt,0);
audio.dispatchEvent(new Event("stalled"));assert.equal(queued.size,1);
audio.dispatchEvent(new Event("timeupdate"));assert.equal(queued.size,0);
station={active:true,id:"two",url:"/stream/two"};listener.tick();assert.equal(listener.wanted,false);
assert.equal(audio.src,"");assert.equal(queued.size,0);
await listener.start();audio.dispatchEvent(new Event("playing"));audio.dispatchEvent(new Event("pause"));assert.equal(listener.wanted,false);
await listener.start();audio.dispatchEvent(new Event("playing"));listener.finish();assert.equal(listener.state,"draining");assert.equal(audio.src,"/stream/two");
audio.ended=true;audio.dispatchEvent(new Event("ended"));assert.equal(audio.src,"");
assert.ok(trace.includes("reconnecting"));console.log("Station listener: reconnect, progress, episode switch and pause verified.");
