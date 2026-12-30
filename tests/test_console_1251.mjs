import { test } from "node:test";
import assert from "node:assert/strict";
import { meterReading } from "../web/src/live/console.js";
test("only real RMS readings produce console levels", () => {
  for (const invalid of ["—","", "Sin señal", "45%", "-23.0", "12 dB"]) assert.equal(meterReading(invalid).signal,false);
  assert.equal(meterReading("-30.0 dBFS").fraction,.5);
  assert.equal(meterReading("-80.0 dBFS").fraction,0);
  assert.equal(meterReading("0.0 dBFS").fraction,1);
  assert.equal(meterReading("2.0 dBFS").fraction,1);
});
