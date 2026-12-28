import test from 'node:test';
import assert from 'node:assert/strict';
import {ScenePlayer, cueEnvelope, envelopeLevel, readyWithin} from '../app/static/scene-player.js';
import {waveform} from '../app/static/audio-monitor.js';

test('persisted speech ducking is used by playback and monitor waveform',()=>{
  const cue={duration_ms:1000,gain_envelope:[[0,0],[100,1],[200,.5],[800,.5],[900,1],[1000,0]]};
  assert.equal(cueEnvelope(cue),cue.gain_envelope);
  assert.equal(envelopeLevel(cueEnvelope(cue),150),.75);
  assert.equal(envelopeLevel(cueEnvelope(cue),500),.5);
  const data=new Float32Array(1000).fill(.8);
  const buffer={sampleRate:1000,numberOfChannels:1,length:data.length,getChannelData:()=>data};
  const {highs}=waveform([{buffer,start_ms:0,end_ms:1000,source_start_ms:0,gain:1,envelope:cueEnvelope(cue)}],1000,10);
  assert.ok(Math.abs(highs[4]-.4)<.001);
  assert.ok(highs[1]>.7);
});

test('optional effects are bounded even if a fetch never resolves',async()=>{
  let completed=false;
  await readyWithin([new Promise(()=>{})],10);
  completed=true;
  assert.ok(completed);
});

test('late effect does not block a ready voice or start mid-cue',async()=>{
  const scene=new ScenePlayer();
  scene.unlock=async()=>{};
  let release;
  const pending=new Promise(resolve=>release=resolve);
  scene.effectBuffer=async id=>{scene.assetCache.set(id,pending);return pending;};
  const cues=[{asset_id:"heartbeat_04",category:"heartbeat",start_ms:0,duration_ms:5000}];
  const turn={sound_policy_version:"scene_v2",timeline_duration_ms:5000,sound_cues:cues,timeline:[{channel:"main",start_ms:0,end_ms:5000}]};
  const voice={duration:5};
  assert.equal(await scene.load(turn,{main:voice}),true);
  assert.equal(scene.buffers.main,voice);
  assert.equal(scene.cueTelemetry[0].status,"late");
  assert.equal(scene.effectBuffers.heartbeat_04,undefined);
  release({duration:10});
  await Promise.resolve();await Promise.resolve();
  assert.equal(scene.effectBuffers.heartbeat_04,undefined,'late download must not mutate active scene');
  assert.equal(scene.cueState(scene.cueTelemetry[0]),"late");
});

test('already cached effect is ready immediately without extra fetch',async()=>{
  const scene=new ScenePlayer();scene.unlock=async()=>{};
  const b={duration:10};scene.decodedEffects.set("rain_01",b);
  const turn={sound_policy_version:"scene_v2",timeline_duration_ms:5000,
       timeline:[{channel:"main",start_ms:0,end_ms:5000}],sound_cues:[{asset_id:"rain_01",duration_ms:5000,start_ms:0}]};
  assert.equal(await scene.load(turn,{main:{duration:5}}),true);
  assert.equal(scene.effectBuffers.rain_01,b);
  assert.equal(scene.cueTelemetry[0].status,"ready");
});
