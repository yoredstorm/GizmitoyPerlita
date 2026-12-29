import test from "node:test";
import assert from "node:assert/strict";
import {turnPauseMs,handoffDeadline} from "../app/static/pauses.js";
test("provider gap is already in the first clip",()=>{
  const t={dialogue_join_next:true,oral_delivery:{pause_ms:200}};
  assert.equal(turnPauseMs(t),0);
  assert.equal(handoffDeadline(1000,t),1000);
  assert.equal(turnPauseMs({...t,dialogue_join_next:false}),200);
});
