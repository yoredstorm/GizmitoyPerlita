import test from 'node:test';
import assert from 'node:assert/strict';
import {ScenePlayer} from '../app/static/scene-player.js';

test('a new cut-in shares the clock without muting the main voice',()=>{
  const p=new ScenePlayer();
  p.buffers={main:{duration:4},listener:{duration:.9}};
  p.events=[
    {kind:"speech",character:"gizmito",channel:"main",start_ms:0,end_ms:2000,source_start_ms:0,gain:1},
    {kind:"cut_in",character:"perlita",channel:"listener",start_ms:1900,end_ms:2800,source_start_ms:0,gain:.88},
    {kind:"resume",character:"gizmito",channel:"main",start_ms:2900,end_ms:4900,source_start_ms:2000,gain:1}];
  const [before,cue,resume]=p.waveTracks();
  assert.ok(before.gain>.6,"the first speaker remains audible");
  assert.ok(cue.gain>.5,"the interruption is more than a soft acknowledgment");
  assert.equal(before.end_ms-resume.source_start_ms,0);
  assert.equal(before.end_ms-cue.start_ms,100);
  p.events[1].kind="reaction";
  assert.equal(p.waveTracks()[0].gain,.09,"legacy overlapping scenes retain existing ducking");
});
