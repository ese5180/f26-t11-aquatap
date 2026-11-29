import {test} from 'node:test';
import assert from 'node:assert/strict';
import {decodeStatus, decodeMotion, decodeZones, decodeLaps, zoneProblems, firmwareAcceptsZones} from '../protocol.mjs';
import {PRESETS, DEFAULT_ZONES, CUES, sameZones, presetFor, parseMetres, metresText, zonesText, scaleFor, scaleTicks, stepFor,
  positionOf, distanceAt, stageFor, handleRange, dragValue} from '../zones.mjs';
import {SwimSimulator, LENGTH_MS, encodeStatus, encodeMotion, encodeZones, encodeLapPage} from '../simulator.mjs';

const pool = {rangeMm: 3000, closeMm: 2000, turnMm: 1200, hysteresisMm: 150};

test('presets are the documented pool and bucket distances, and both are sendable', () => {
  assert.deepEqual(PRESETS.map(p => p.id), ['pool', 'bucket']);
  assert.deepEqual({...PRESETS[0].zones}, pool);
  assert.deepEqual({...PRESETS[1].zones}, {rangeMm: 600, closeMm: 400, turnMm: 200, hysteresisMm: 50});
  assert.equal(DEFAULT_ZONES, PRESETS[0].zones);
  for (const p of PRESETS) { assert.deepEqual(zoneProblems(p.zones), [], p.id); assert.ok(firmwareAcceptsZones(p.zones), p.id); assert.ok(Object.isFrozen(p.zones)); }
});
test('presets are recognised from distances, and anything else is custom', () => {
  assert.equal(presetFor({...pool}), 'pool');
  assert.equal(presetFor({rangeMm: 600, closeMm: 400, turnMm: 200, hysteresisMm: 50}), 'bucket');
  assert.equal(presetFor({...pool, hysteresisMm: 100}), null);
  assert.equal(sameZones(pool, {...pool}), true); assert.equal(sameZones(pool, null), false);
});
test('cue descriptions follow the status stages', () => {
  assert.deepEqual(CUES.map(c => c.key), ['clear', 'range', 'close', 'turn', 'fault']);
  assert.deepEqual(CUES.filter(c => c.field).map(c => c.field), ['rangeMm', 'closeMm', 'turnMm']);
  assert.deepEqual(CUES.slice(1, 4).map(c => c.name), ['Slow pulse', 'Faster pulse', 'Turn-now buzz']);
});
test('metre input becomes whole millimetres; anything else is not a number', () => {
  for (const [text, mm] of [['1.2', 1200], ['1,20', 1200], [' .05 ', 50], ['0.155', 155], ['3', 3000], ['2.', 2000], ['6.000', 6000]]) assert.equal(parseMetres(text), mm, text);
  for (const text of ['', ' ', 'abc', '-1', '1.2.3', '1e3', '٣', null]) assert.ok(Number.isNaN(parseMetres(text)), String(text));
  assert.equal(metresText(3000), '3.00'); assert.equal(metresText(1234), '1.234'); assert.equal(metresText(50), '0.05'); assert.equal(metresText(NaN), '');
  assert.equal(zonesText(pool), '3.00 · 2.00 · 1.20 m'); assert.equal(zonesText(null), '—');
});
test('the diagram scale fits the zones plus some clear water', () => {
  assert.equal(scaleFor(pool), 4000);
  assert.equal(scaleFor(PRESETS[1].zones), 1000);
  assert.equal(scaleFor({...pool, rangeMm: 6000}), 6000);
  assert.equal(scaleFor({rangeMm: NaN}), 4000);
  assert.deepEqual(scaleTicks(4000), [0, 1000, 2000, 3000, 4000]);
  assert.deepEqual(scaleTicks(1000), [0, 200, 400, 600, 800, 1000]);
  assert.equal(stepFor(1000), 10); assert.equal(stepFor(4000), 50);
});
test('positions run from the far end (0) to the wall (1) and invert', () => {
  assert.equal(positionOf(4000, 4000), 0); assert.equal(positionOf(0, 4000), 1); assert.equal(positionOf(9000, 4000), 0);
  for (const mm of [0, 120, 1999, 3000]) assert.ok(Math.abs(distanceAt(positionOf(mm, 4000), 4000) - mm) < 1e-9);
  assert.equal(distanceAt(-0.5, 4000), 4000); assert.equal(distanceAt(2, 4000), 0);
});
test('a steady reading starts the same stage as the firmware (thresholds inclusive)', () => {
  assert.deepEqual([null, 5000, 3001, 3000, 2001, 2000, 1201, 1200, 50].map(mm => stageFor(pool, mm)), [0, 0, 0, 1, 1, 2, 2, 3, 3]);
});
test('dragged markers stay in order with room for the hysteresis', () => {
  assert.deepEqual(handleRange('closeMm', pool, 10), {min: 1360, max: 2840});
  assert.deepEqual(handleRange('rangeMm', pool, 10), {min: 2160, max: 6000});
  assert.deepEqual(handleRange('turnMm', pool, 10), {min: 100, max: 1840});
  assert.equal(dragValue('closeMm', 2537, pool, 10), 2540);
  assert.equal(dragValue('closeMm', 2537, pool, 50), 2550);
  assert.equal(dragValue('closeMm', 9999, pool, 10), 2840);
  assert.equal(dragValue('turnMm', -50, pool, 10), 100);
  assert.equal(dragValue('rangeMm', 1000, pool, 10), 2160);
  for (const [field, mm] of [['rangeMm', 2000], ['closeMm', 0], ['closeMm', 6000], ['turnMm', 5000]])
    assert.deepEqual(zoneProblems({...pool, [field]: dragValue(field, mm, pool, 10)}), [], `${field} ${mm}`);
  const squeezed = {rangeMm: 480, closeMm: 400, turnMm: 380, hysteresisMm: 50};
  assert.equal(dragValue('closeMm', 450, squeezed, 10), 400, 'no room: unchanged');
  assert.equal(dragValue('closeMm', 2000, {...pool, rangeMm: NaN}, 10), 2000, 'an invalid neighbour is ignored');
});

test('simulated packets round-trip through the real decoders', () => {
  const s = decodeStatus(encodeStatus({stage: 2, flags: 27, motor: 80, distanceMm: 1840, laps: 70000, sessionMs: 123456}));
  assert.deepEqual([s.stage, s.motor, s.distanceMm, s.laps, s.sessionMs], [2, 80, 1840, 65535, 123456], 'laps saturate like the firmware');
  assert.deepEqual([s.sonarOk, s.hapticOk, s.logFull, s.testCue, s.imuOk], [true, true, false, true, true]);
  assert.equal(decodeStatus(encodeStatus({stage: 0, flags: 1, motor: 0, distanceMm: null, laps: 0, sessionMs: 0})).distanceMm, null);
  const m = decodeMotion(encodeMotion({rateX10: 330, samples: 9, errors: 1, strokes: 4, turns: 2, ageMs: 12, accelMg: [-5, 6, 1000], gyroMdps: [-70000, 0, 3]}));
  assert.deepEqual([m.valid, m.prototype, m.rate, m.samples, m.errors, m.strokes, m.turns, m.ageMs], [true, true, 33, 9, 1, 4, 2, 12]);
  assert.deepEqual(m.accelMg, [-5, 6, 1000]); assert.deepEqual(m.gyroMdps, [-70000, 0, 3]);
  assert.equal(decodeMotion(encodeMotion({})).ageMs, null);
  assert.deepEqual(decodeZones(encodeZones(pool)), pool);
  const laps = [{wallMs: 36000, turnMs: 1400}, {wallMs: 72000, turnMs: 1630}];
  assert.deepEqual(decodeLaps(encodeLapPage(80, 82, laps), 80).laps.map(l => l.index), [81, 82]);
});
test('the simulated swimmer follows the alert distances it holds', () => {
  let now = 0;
  const sim = new SwimSimulator({now: () => now, offsetMs: 0});
  const stages = new Set();
  for (now = 0; now < LENGTH_MS; now += 100) { const s = sim.status(); stages.add(s.stage); assert.equal(s.stage, stageFor(sim.zones, s.distanceMm)); }
  assert.deepEqual([...stages].sort(), [0, 1, 2, 3]);
  sim.setZones({rangeMm: 600, closeMm: 400, turnMm: 200, hysteresisMm: 50});
  const seen = new Set();
  for (now = LENGTH_MS; now < 2 * LENGTH_MS; now += 100) seen.add(sim.status().stage);
  assert.deepEqual([...seen].sort(), [0, 1, 2, 3], 'bucket zones are reached too');
  assert.throws(() => sim.setZones({...pool, turnMm: 2500}));
  sim.testCue(3); assert.equal(sim.status().motor, 100); assert.ok(sim.status().flags & 8);
  now += 3001; assert.equal(sim.status().flags & 8, 0);
  sim.newSession(); assert.equal(sim.status().laps, 0); assert.deepEqual(sim.laps(), []);
});
