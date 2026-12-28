import test from 'node:test';
import assert from 'node:assert/strict';
import {handoffDeadline,remainingHandoffMs} from '../app/static/pauses.js';

test('organic handoff budgets preparation inside the editorial pause',()=>{
  const t={oral_delivery:{pause_ms:260},sound_tail_ms:60};
  const deadline=handoffDeadline(1000,t);
  assert.equal(deadline,1200);
  assert.equal(remainingHandoffMs(deadline,1080,45),75);
  assert.equal(remainingHandoffMs(deadline,1220,45),0);
  assert.equal(remainingHandoffMs(null,1220),0);
});
test('a sound tail longer than the pause creates no extra wait',()=>{
  assert.equal(handoffDeadline(1500,{oral_delivery:{pause_ms:150},sound_tail_ms:300}),1500);
});
