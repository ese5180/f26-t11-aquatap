// AquaTap swim service, wire format 1 (firmware src/swim_packets.c, 7.2.0 and
// later). All multibyte fields are little endian. tools/test_dashboard_contract.py
// decodes the firmware's own golden vectors with this module: change both ends
// together, with a new format version, if a layout ever changes.
export const UUID = Object.freeze(Object.fromEntries(
  ['service', 'status', 'laps', 'control', 'zones', 'motion'].map((name, i) =>
    [name, `41717561-5461-7000-8000-${String(i + 1).padStart(12, '0')}`])));
export const STAGES = ['Clear water', 'Wall in range', 'Close to wall', 'Turn cue', 'Sonar unavailable'];
export const STAGE_KEYS = ['clear', 'range', 'close', 'turn', 'fault'];

export function view(bytes) {
  if (bytes instanceof DataView) return bytes;
  if (ArrayBuffer.isView(bytes)) return new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  return new DataView(bytes);
}

function packet(bytes, min, version = true) {
  const v = view(bytes);
  if (v.byteLength < min) throw new Error(`Incomplete Bluetooth packet: ${v.byteLength}/${min} bytes.`);
  if (version && v.getUint8(0) !== 1) throw new Error('This firmware packet format is not supported.');
  return v;
}

export function decodeStatus(bytes) {
  const v = packet(bytes, 12), stage = v.getUint8(1), flags = v.getUint8(2), motor = v.getUint8(3);
  if (stage > 4 || motor > 100) throw new Error('Invalid swim status packet.');
  const distance = v.getUint16(4, true);
  return {stage, flags, motor, distanceMm: distance === 65535 ? null : distance, laps: v.getUint16(6, true),
    sessionMs: v.getUint32(8, true), sonarOk: !!(flags & 1), hapticOk: !!(flags & 2),
    logFull: !!(flags & 4), testCue: !!(flags & 8), imuOk: !!(flags & 16)};
}

export function decodeMotion(bytes) {
  const v = packet(bytes, 42), flags = v.getUint8(1), age = v.getUint32(20, true);
  const accelMg = [0, 1, 2].map(i => v.getInt16(24 + i * 2, true));
  const gyroMdps = [0, 1, 2].map(i => v.getInt32(30 + i * 4, true));
  return {flags, ready: !!(flags & 1), valid: !!(flags & 2), prototype: !!(flags & 4),
    rate: v.getUint16(2, true) / 10, samples: v.getUint32(4, true), errors: v.getUint32(8, true),
    strokes: v.getUint32(12, true), turns: v.getUint32(16, true), ageMs: age === 0xffffffff ? null : age,
    accelMg, gyroMdps, accel: accelMg.map(x => x / 1000), gyro: gyroMdps.map(x => x / 1000)};
}

// Alert distances in millimetres: range starts the slow pulse, close the
// faster pulse and turn the continuous turn-now buzz; a cue steps back down
// only once the reading is `hysteresis` beyond its distance.
export const ZONE_FIELDS = Object.freeze(['rangeMm', 'closeMm', 'turnMm', 'hysteresisMm']);
// What the dashboard sends: a narrower, swimmer-sensible subset of what the
// firmware accepts (firmwareAcceptsZones).
export const ZONE_LIMITS = Object.freeze({
  rangeMm: Object.freeze({min: 300, max: 6000}),
  closeMm: Object.freeze({min: 200, max: 6000}),
  turnMm: Object.freeze({min: 100, max: 6000}),
  hysteresisMm: Object.freeze({min: 0, max: 1000}),
});
export const ZONE_NAMES = Object.freeze({rangeMm: 'Slow pulse', closeMm: 'Faster pulse', turnMm: 'Turn-now buzz', hysteresisMm: 'Hysteresis'});
const metres = mm => `${(mm / 1000).toFixed(mm % 10 ? 3 : 2)} m`;

// Every reason these distances cannot be sent, at most one per field:
// [{field, message, related: [other fields involved]}]. Empty when valid.
export function zoneProblems(z) {
  const problems = [], seen = new Set();
  const add = (field, message, related = []) => {
    if (!seen.has(field)) { seen.add(field); problems.push({field, message, related}); }
  };
  const ok = {};
  for (const field of ZONE_FIELDS) {
    const value = z?.[field], {min, max} = ZONE_LIMITS[field];
    if (!Number.isInteger(value)) add(field, `${ZONE_NAMES[field]}: enter a distance in metres.`);
    else if (value < min || value > max) add(field, `${ZONE_NAMES[field]}: use ${metres(min)} to ${metres(max)}.`);
    ok[field] = Number.isInteger(value);
  }
  if (ok.rangeMm && ok.closeMm && z.closeMm >= z.rangeMm)
    add('closeMm', `Faster pulse must start closer to the wall than the slow pulse (${metres(z.rangeMm)}).`, ['rangeMm']);
  if (ok.closeMm && ok.turnMm && z.turnMm >= z.closeMm)
    add('turnMm', `Turn-now buzz must start closer to the wall than the faster pulse (${metres(z.closeMm)}).`, ['closeMm']);
  if (ok.rangeMm && ok.closeMm && ok.turnMm && ok.hysteresisMm && z.turnMm < z.closeMm && z.closeMm < z.rangeMm) {
    const gap = Math.min(z.closeMm - z.turnMm, z.rangeMm - z.closeMm);
    if (z.hysteresisMm >= gap)
      add('hysteresisMm', `Hysteresis must be smaller than the smallest gap between alert distances (${metres(gap)}).`);
  }
  return problems;
}

export function validateZones(z) {
  const [problem] = zoneProblems(z);
  if (problem) throw new Error(problem.message);
  return z;
}

// The firmware's own rule (swim_zones_valid() and the 6 m sonar limit in
// swim.c). A pod can hold distances outside ZONE_LIMITS, e.g. written with
// nRF Connect, so reading them must not fail.
export function firmwareAcceptsZones(z) {
  if (!ZONE_FIELDS.every(k => Number.isInteger(z?.[k]) && z[k] >= 0 && z[k] <= 0xffff)) return false;
  const {rangeMm, closeMm, turnMm, hysteresisMm} = z;
  return turnMm > 0 && turnMm < closeMm && closeMm < rangeMm && rangeMm <= 6000 &&
    hysteresisMm < closeMm - turnMm && hysteresisMm < rangeMm - closeMm;
}

export function decodeZones(bytes) {
  const v = packet(bytes, 8, false);
  const z = {rangeMm: v.getUint16(0, true), closeMm: v.getUint16(2, true), turnMm: v.getUint16(4, true), hysteresisMm: v.getUint16(6, true)};
  if (!firmwareAcceptsZones(z)) throw new Error('AquaTap reported alert distances it does not accept. Check that it runs AquaTap firmware 7.2.0 or later.');
  return z;
}

export function command(op, ...args) {
  if (op === 1 && args.length === 0) return Uint8Array.of(1);
  if (op === 2 && args.length === 1 && Number.isInteger(args[0]) && args[0] >= 0 && args[0] <= 4) return Uint8Array.of(2, args[0]);
  if (op === 3 && args.length === 1 && Number.isInteger(args[0]) && args[0] >= 0 && args[0] <= 199) {
    const a = new Uint8Array(3); a[0] = 3; new DataView(a.buffer).setUint16(1, args[0], true); return a;
  }
  if (op === 4 && args.length === 1) {
    const z = validateZones(args[0]), a = new Uint8Array(9), v = new DataView(a.buffer); a[0] = 4;
    ZONE_FIELDS.forEach((k, i) => v.setUint16(1 + i * 2, z[k], true)); return a;
  }
  throw new Error('Invalid device command.');
}

export function decodeLaps(bytes, expectedFirst) {
  const v = packet(bytes, 6), n = v.getUint8(1), first = v.getUint16(2, true), logged = v.getUint16(4, true);
  if (n > 80 || logged > 200 || first !== expectedFirst || first + n > logged || v.byteLength < 6 + n * 6)
    throw new Error('Incomplete or inconsistent lap log. Sync it again.');
  const laps = [];
  for (let i = 0; i < n; i++) laps.push({index: first + i + 1, wallMs: v.getUint32(6 + i * 6, true), turnMs: v.getUint16(10 + i * 6, true)});
  return {first, logged, laps};
}

export function splits(laps) {
  let previous = 0;
  return laps.map(l => { const split = l.wallMs >= previous ? l.wallMs - previous : null; previous = l.wallMs; return {...l, splitMs: split}; });
}

export function duration(ms) {
  if (ms == null || !Number.isFinite(ms)) return '—';
  const n = Math.max(0, Math.floor(ms / 1000)), s = String(n % 60).padStart(2, '0'), m = String(Math.floor(n / 60) % 60).padStart(2, '0');
  return n >= 3600 ? `${Math.floor(n / 3600)}:${m}:${s}` : `${m}:${s}`;
}

export function csv(rows) {
  const cell = x => `"${String(x ?? '').replaceAll('"', '""')}"`;
  return rows.map(row => row.map(cell).join(',')).join('\r\n');
}
