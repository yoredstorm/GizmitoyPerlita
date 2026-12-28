import test from 'node:test';
import assert from 'node:assert/strict';
import {turnPauseMs} from '../app/static/pauses.js';
test('canonical pause overrides old horror floor; old records still use it',()=>{
  const base={action:"banter",genre:"horror",dialogue:{voice:{pause_after_ms:220}}};
  assert.equal(turnPauseMs(base),650);
  assert.equal(turnPauseMs({...base,oral_delivery:{kind:"handoff",pause_ms:170}}),170);
  assert.equal(turnPauseMs({...base,oral_delivery:{kind:"suspense",pause_ms:800}}),800);
});
