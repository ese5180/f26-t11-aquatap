// Firmware <-> browser dashboard contract (node --test).
//
// Decodes the golden vectors written by aquatap_ble/tests/swim_packets (the
// firmware's own encoders in src/swim_packets.c) with the dashboard's
// protocol.mjs, and checks that every command the dashboard can send is a
// command the firmware parser accepts, byte for byte.
//
// Environment:
//   AQUATAP_VECTORS            vectors.json (default build/swim_packets-tests/vectors.json)
//   AQUATAP_DASHBOARD_PROTOCOL protocol.mjs to test (default tools/dashboard/protocol.mjs,
//                              a byte-identical copy of the dashboard's dist/protocol.mjs)
// Run through tools/test_dashboard_contract.py, which regenerates the vectors
// and checks the copy against the live dashboard source first.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, '..');
const vectorsPath = process.env.AQUATAP_VECTORS ?? path.join(repo, 'build', 'swim_packets-tests', 'vectors.json');
const protocolPath = process.env.AQUATAP_DASHBOARD_PROTOCOL ?? path.join(here, 'dashboard', 'protocol.mjs');
const P = await import(pathToFileURL(protocolPath).href);
const V = JSON.parse(readFileSync(vectorsPath, 'utf8'));

const bytes = hex => Uint8Array.from(hex.match(/../g) ?? [], b => parseInt(b, 16));
const hexOf = a => Array.from(a, b => b.toString(16).padStart(2, '0')).join('');

test('wire format version matches', () => {
  assert.equal(V.format, 1);
});

test('status packets decode to the firmware fields', () => {
  for (const v of V.status) {
    const s = P.decodeStatus(bytes(v.hex));
    assert.equal(bytes(v.hex).length, 12);
    assert.equal(s.stage, v.stage);
    assert.equal(s.flags, v.flags);
    assert.equal(s.motor, v.motor);
    assert.equal(s.distanceMm, v.distance_mm === 65535 ? null : v.distance_mm);
    assert.equal(s.laps, Math.min(v.laps, 65535));
    assert.equal(s.sessionMs, v.session_ms);
    assert.equal(s.sonarOk, !!(v.flags & 1));
    assert.equal(s.hapticOk, !!(v.flags & 2));
    assert.equal(s.logFull, !!(v.flags & 4));
    assert.equal(s.testCue, !!(v.flags & 8));
    assert.equal(s.imuOk, !!(v.flags & 16));
  }
});

test('no echo and missing sensor stay distinguishable', () => {
  const noEcho = P.decodeStatus(bytes(V.status.find(v => v.stage === 0 && v.distance_mm === 65535).hex));
  const fault = P.decodeStatus(bytes(V.status.find(v => v.stage === 4).hex));
  assert.equal(noEcho.distanceMm, null);
  assert.equal(noEcho.sonarOk, true);
  assert.equal(fault.distanceMm, null);
  assert.equal(fault.sonarOk, false);
  assert.equal(P.STAGE_KEYS[fault.stage], 'fault');
});

test('motion packets decode to the firmware fields', () => {
  for (const v of V.motion) {
    const m = P.decodeMotion(bytes(v.hex));
    assert.equal(bytes(v.hex).length, 42);
    assert.equal(m.ready, v.ready);
    assert.equal(m.valid, v.valid);
    assert.equal(m.prototype, true, 'motion counters must stay labelled as prototype candidates');
    assert.equal(m.rate, v.rate_x10 / 10);
    assert.equal(m.samples, v.samples);
    assert.equal(m.errors, v.errors);
    assert.equal(m.strokes, v.strokes);
    assert.equal(m.turns, v.turns);
    assert.equal(m.ageMs, v.age_ms === 0xffffffff ? null : v.age_ms);
    assert.deepEqual(m.accelMg, v.accel_mg);
    assert.deepEqual(m.gyroMdps, v.gyro_mdps);
  }
});

test('zone packets decode and round-trip through the dashboard command', () => {
  for (const v of V.zones) {
    const z = P.decodeZones(bytes(v.hex));
    assert.deepEqual(z, { rangeMm: v.range_mm, closeMm: v.close_mm, turnMm: v.turn_mm, hysteresisMm: v.hysteresis_mm });
    assert.equal(hexOf(P.command(4, z)), '04' + v.hex);
  }
});

test('lap pages decode with pagination', () => {
  for (const v of V.laps) {
    const page = P.decodeLaps(bytes(v.hex), v.first);
    assert.equal(page.first, v.first);
    assert.equal(page.logged, v.logged);
    assert.equal(page.laps.length, v.entries.length);
    page.laps.forEach((lap, i) => {
      assert.equal(lap.index, v.first + i + 1);
      assert.equal(lap.wallMs, v.entries[i][0]);
      assert.equal(lap.turnMs, v.entries[i][1]);
    });
  }
  // A page requested for another index is rejected rather than misnumbered.
  const second = V.laps.find(v => v.first === 80);
  assert.throws(() => P.decodeLaps(bytes(second.hex), 0));
});

test('every dashboard command is accepted by the firmware parser', () => {
  const accepted = new Map(V.control.filter(c => c.result === 'ok').map(c => [c.hex, c]));
  const sent = [
    P.command(1),
    ...[0, 1, 2, 3, 4].map(stage => P.command(2, stage)),
    P.command(3, 0), P.command(3, 80),
    P.command(4, { rangeMm: 3000, closeMm: 2000, turnMm: 1200, hysteresisMm: 150 }),
    P.command(4, { rangeMm: 600, closeMm: 400, turnMm: 200, hysteresisMm: 50 }),
  ].map(hexOf);
  const missing = sent.filter(h => !accepted.has(h));
  assert.deepEqual(missing, [], 'commands without a firmware vector');
  for (const h of sent) {
    const c = accepted.get(h);
    assert.equal(c.op, parseInt(h.slice(0, 2), 16));
    if (c.op === 2) assert.equal(c.stage, parseInt(h.slice(2, 4), 16));
    if (c.op === 3) assert.equal(c.first, parseInt(h.slice(4, 6) + h.slice(2, 4), 16));
  }
});

test('the firmware rejects what the dashboard never sends', () => {
  const rejected = V.control.filter(c => c.result !== 'ok').map(c => c.hex);
  assert.ok(rejected.includes('0205'), 'stage 5 test cue');
  assert.ok(rejected.includes('05'), 'unknown opcode');
  assert.ok(rejected.includes(''), 'empty write');
  assert.throws(() => P.command(2, 5));
  assert.throws(() => P.command(3, 200));
});
