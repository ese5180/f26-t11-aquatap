import {test} from 'node:test';
import assert from 'node:assert/strict';
import {UUID, ZONE_FIELDS, ZONE_LIMITS, decodeStatus, decodeMotion, decodeZones, decodeLaps, validateZones, zoneProblems,
  firmwareAcceptsZones, command, splits, duration, csv} from '../protocol.mjs';

const zones = {rangeMm: 3000, closeMm: 2000, turnMm: 1200, hysteresisMm: 150};
const zoneBytes = z => { const a = new Uint8Array(8), v = new DataView(a.buffer); ZONE_FIELDS.forEach((k, i) => v.setUint16(i * 2, z[k], true)); return a; };

test('UUIDs match all six existing firmware attributes', () => {
  assert.equal(UUID.service, '41717561-5461-7000-8000-000000000001'); assert.equal(UUID.motion, '41717561-5461-7000-8000-000000000006');
});
test('no-echo packet retains healthy sonar and unknown distance', () => {
  const s = decodeStatus(Uint8Array.of(1, 0, 19, 0, 255, 255, 3, 0, 224, 147, 4, 0));
  assert.equal(s.distanceMm, null); assert.equal(s.sonarOk, true); assert.equal(s.imuOk, true); assert.equal(s.laps, 3); assert.equal(s.sessionMs, 300000);
});
test('status preserves fault, test-cue, log-full and motor command semantics', () => {
  const s = decodeStatus(Uint8Array.of(1, 4, 14, 60, 255, 255, 255, 255, 0, 0, 0, 0));
  assert.equal(s.stage, 4); assert.equal(s.motor, 60); assert.equal(s.sonarOk, false); assert.equal(s.testCue, true); assert.equal(s.logFull, true); assert.equal(s.laps, 65535);
});
test('subarray decoding respects byte offset', () => {
  const a = new Uint8Array(20); a.set([1, 0, 3, 0, 160, 15, 2, 0, 0, 0, 0, 0], 4); assert.equal(decodeStatus(a.subarray(4, 16)).distanceMm, 4000);
});
test('incomplete, unsupported and malformed status packets are rejected', () => {
  assert.throws(() => decodeStatus(new Uint8Array(11)), /Incomplete/);
  assert.throws(() => decodeStatus(Uint8Array.of(2, ...new Uint8Array(11))), /format/);
  assert.throws(() => decodeStatus(Uint8Array.of(1, 8, ...new Uint8Array(10))), /Invalid/);
});
test('six-axis signed readings and units match firmware packet layout', () => {
  const a = new Uint8Array(42), v = new DataView(a.buffer); a[0] = 1; a[1] = 7;
  v.setUint16(2, 625, true); v.setUint32(4, 1200, true); v.setUint32(8, 2, true); v.setUint32(12, 7, true); v.setUint32(16, 3, true); v.setUint32(20, 15, true);
  [-267, 150, 986].forEach((x, i) => v.setInt16(24 + i * 2, x, true)); [45447, -3622, -559].forEach((x, i) => v.setInt32(30 + i * 4, x, true));
  const m = decodeMotion(a);
  assert.deepEqual(m.accel, [-0.267, 0.15, 0.986]); assert.deepEqual(m.gyro, [45.447, -3.622, -0.559]); assert.equal(m.rate, 62.5);
  assert.equal(m.samples, 1200); assert.equal(m.strokes, 7); assert.equal(m.turns, 3); assert.equal(m.errors, 2); assert.equal(m.valid, true); assert.equal(m.ageMs, 15);
});
test('missing/invalid IMU samples are never presented as fresh', () => {
  const a = new Uint8Array(42), v = new DataView(a.buffer); a[0] = 1; a[1] = 4; v.setUint32(20, 0xffffffff, true);
  const m = decodeMotion(a); assert.equal(m.valid, false); assert.equal(m.ready, false); assert.equal(m.ageMs, null); assert.equal(m.prototype, true);
  assert.throws(() => decodeMotion(a.slice(0, 41)), /Incomplete/);
});
test('zone command matches documented pool and bucket commands byte for byte', () => {
  assert.deepEqual([...command(4, zones)], [4, 184, 11, 208, 7, 176, 4, 150, 0]);
  assert.deepEqual([...command(4, {rangeMm: 600, closeMm: 400, turnMm: 200, hysteresisMm: 50})], [4, 88, 2, 144, 1, 200, 0, 50, 0]);
  assert.deepEqual(decodeZones(command(4, zones).subarray(1)), zones);
});
test('zone ordering, gap hysteresis, bounds and NaN cannot reach the device', () => {
  for (const z of [{...zones, turnMm: 2500}, {...zones, hysteresisMm: 1000}, {...zones, rangeMm: 7000}, {...zones, closeMm: NaN}, {...zones, turnMm: 100.5}])
    assert.throws(() => validateZones(z));
});

test('zone problems name the field to fix and the fields involved', () => {
  assert.deepEqual(zoneProblems(zones), []);
  const order = zoneProblems({...zones, closeMm: 3200});
  assert.equal(order.length, 1); assert.equal(order[0].field, 'closeMm'); assert.deepEqual(order[0].related, ['rangeMm']); assert.match(order[0].message, /closer to the wall than the slow pulse \(3\.00 m\)/);
  const turn = zoneProblems({...zones, turnMm: 2000});
  assert.equal(turn[0].field, 'turnMm'); assert.deepEqual(turn[0].related, ['closeMm']);
  const hysteresis = zoneProblems({...zones, closeMm: 2700, hysteresisMm: 300});
  assert.deepEqual(hysteresis.map(p => p.field), ['hysteresisMm']); assert.match(hysteresis[0].message, /0\.30 m/);
  const limits = zoneProblems({...zones, rangeMm: 6500, turnMm: 50});
  assert.deepEqual(limits.map(p => p.field), ['rangeMm', 'turnMm']); assert.match(limits[0].message, /0\.30 m to 6\.00 m/);
  const blank = zoneProblems({...zones, closeMm: NaN});
  assert.deepEqual(blank.map(p => p.field), ['closeMm']); assert.match(blank[0].message, /enter a distance/);
  assert.equal(zoneProblems(null).length, 4);
});

// The validator this dashboard shipped with (7.2.0 era): zoneProblems() must
// accept and reject exactly the same distances, so nothing the firmware was
// promised changes.
function legacyValidate(z) {
  const a = ['rangeMm', 'closeMm', 'turnMm', 'hysteresisMm'].map(k => z[k]);
  if (a.some(x => !Number.isInteger(x))) return false;
  if (z.rangeMm < 300 || z.rangeMm > 6000 || z.closeMm < 200 || z.closeMm > 6000 || z.turnMm < 100 || z.turnMm > 6000 || z.hysteresisMm < 0 || z.hysteresisMm > 1000) return false;
  if (!(z.turnMm < z.closeMm && z.closeMm < z.rangeMm)) return false;
  return z.hysteresisMm < Math.min(z.closeMm - z.turnMm, z.rangeMm - z.closeMm);
}
test('zone problems accept exactly what the previous validator accepted', () => {
  const distances = [NaN, -50, 0, 50, 99, 100, 150, 199, 200, 250, 299, 300, 400, 600, 1200, 1500, 2000, 3000, 5999, 6000, 6001];
  const hysteresis = [NaN, -1, 0, 1, 49, 50, 150, 399, 400, 999, 1000, 1001, 2.5];
  let checked = 0;
  for (const rangeMm of distances) for (const closeMm of distances) for (const turnMm of distances) for (const hysteresisMm of hysteresis) {
    const z = {rangeMm, closeMm, turnMm, hysteresisMm};
    assert.equal(zoneProblems(z).length === 0, legacyValidate(z), JSON.stringify(z)); checked++;
  }
  assert.ok(checked > 100000);
});

test('the pod’s own distances decode even outside the dashboard limits', () => {
  // Accepted by swim_zones_valid() and the 6 m sonar limit, e.g. written with nRF Connect.
  for (const z of [{rangeMm: 250, closeMm: 150, turnMm: 80, hysteresisMm: 20}, {rangeMm: 3, closeMm: 2, turnMm: 1, hysteresisMm: 0}]) {
    assert.ok(zoneProblems(z).length > 0, 'outside the dashboard limits');
    assert.deepEqual(decodeZones(zoneBytes(z)), z);
  }
  const widest = {rangeMm: 6000, closeMm: 5000, turnMm: 4000, hysteresisMm: 999};
  assert.deepEqual(decodeZones(zoneBytes(widest)), widest);
  for (const z of [{...zones, turnMm: 0}, {...zones, turnMm: 2000}, {...zones, closeMm: 3000}, {...zones, hysteresisMm: 800}, {...zones, hysteresisMm: 1000}, {rangeMm: 6001, closeMm: 2000, turnMm: 1200, hysteresisMm: 150}])
    assert.throws(() => decodeZones(zoneBytes(z)), /does not accept/, JSON.stringify(z));
  assert.throws(() => decodeZones(new Uint8Array(7)), /Incomplete/);
});
test('firmware acceptance mirrors swim_zones_valid() boundaries', () => {
  assert.equal(firmwareAcceptsZones({rangeMm: 2001, closeMm: 2000, turnMm: 1, hysteresisMm: 0}), true);
  assert.equal(firmwareAcceptsZones({rangeMm: 3000, closeMm: 2000, turnMm: 1200, hysteresisMm: 799}), true);
  assert.equal(firmwareAcceptsZones({rangeMm: 3000, closeMm: 2000, turnMm: 1200, hysteresisMm: 800}), false);
  assert.equal(firmwareAcceptsZones({rangeMm: 2000, closeMm: 2000, turnMm: 1200, hysteresisMm: 0}), false);
  assert.equal(firmwareAcceptsZones({rangeMm: 3000, closeMm: 2000, turnMm: 1200}), false);
  for (const [field, {min, max}] of Object.entries(ZONE_LIMITS)) assert.ok(min >= 0 && max <= 6000, field);
});

test('only valid operations and bounded lap pages can be encoded', () => {
  assert.deepEqual([...command(1)], [1]); assert.deepEqual([...command(2, 3)], [2, 3]); assert.deepEqual([...command(2, 0)], [2, 0]); assert.deepEqual([...command(3, 160)], [3, 160, 0]);
  assert.throws(() => command(2, 5)); assert.throws(() => command(3, 200)); assert.throws(() => command(1, 1));
});
test('lap paging decodes wall timestamps and departure durations', () => {
  const a = new Uint8Array(18), v = new DataView(a.buffer); a[0] = 1; a[1] = 2; v.setUint16(2, 80, true); v.setUint16(4, 82, true); v.setUint32(6, 36000, true); v.setUint16(10, 1650, true); v.setUint32(12, 72000, true); v.setUint16(16, 1850, true);
  assert.deepEqual(decodeLaps(a, 80).laps, [{index: 81, wallMs: 36000, turnMs: 1650}, {index: 82, wallMs: 72000, turnMs: 1850}]);
  assert.throws(() => decodeLaps(a, 0)); assert.throws(() => decodeLaps(a.slice(0, 17), 80));
});
test('empty lap logs and descending timestamps do not manufacture splits', () => {
  assert.deepEqual(decodeLaps(Uint8Array.of(1, 0, 0, 0, 0, 0), 0).laps, []);
  assert.deepEqual(splits([{wallMs: 36000}, {wallMs: 70000}, {wallMs: 2}]).map(l => l.splitMs), [36000, 34000, null]);
});
test('durations and CSV preserve empty fields, quotes and line breaks', () => {
  assert.equal(duration(65000), '01:05'); assert.equal(duration(3661000), '1:01:01'); assert.equal(duration(null), '—');
  assert.equal(csv([['a"b', null, -3], ['line\nbreak', 'x', 0]]), '"a""b","","-3"\r\n"line\nbreak","x","0"');
});
