// A simulated swimmer for the demo mode and the developer Bluetooth mock.
// Packets are encoded in the firmware's wire format, so the demo exercises
// the same decoders as a real AquaTap. Nothing here talks to hardware.
import {firmwareAcceptsZones} from './protocol.mjs';
import {DEFAULT_ZONES, stageFor} from './zones.mjs';

export const LENGTH_MS = 36000;

export function encodeStatus({stage, flags, motor, distanceMm, laps, sessionMs}) {
  const a = new Uint8Array(12), v = new DataView(a.buffer);
  a[0] = 1; a[1] = stage; a[2] = flags; a[3] = motor;
  v.setUint16(4, distanceMm ?? 0xffff, true);
  v.setUint16(6, Math.min(laps, 0xffff), true);
  v.setUint32(8, sessionMs >>> 0, true);
  return a;
}

export function encodeMotion({ready = true, valid = true, rateX10 = 0, samples = 0, errors = 0, strokes = 0, turns = 0, ageMs = null, accelMg = [0, 0, 0], gyroMdps = [0, 0, 0]}) {
  const a = new Uint8Array(42), v = new DataView(a.buffer);
  a[0] = 1; a[1] = (ready ? 1 : 0) | (valid ? 2 : 0) | 4;
  v.setUint16(2, rateX10, true);
  v.setUint32(4, samples >>> 0, true); v.setUint32(8, errors >>> 0, true);
  v.setUint32(12, strokes >>> 0, true); v.setUint32(16, turns >>> 0, true);
  v.setUint32(20, ageMs ?? 0xffffffff, true);
  for (let i = 0; i < 3; i++) { v.setInt16(24 + i * 2, accelMg[i], true); v.setInt32(30 + i * 4, gyroMdps[i], true); }
  return a;
}

export function encodeZones(z) {
  const a = new Uint8Array(8), v = new DataView(a.buffer);
  ['rangeMm', 'closeMm', 'turnMm', 'hysteresisMm'].forEach((k, i) => v.setUint16(i * 2, z[k], true));
  return a;
}

export function encodeLapPage(first, logged, laps) {
  const n = Math.min(80, laps.length), a = new Uint8Array(6 + n * 6), v = new DataView(a.buffer);
  a[0] = 1; a[1] = n; v.setUint16(2, first, true); v.setUint16(4, logged, true);
  for (let i = 0; i < n; i++) { v.setUint32(6 + i * 6, laps[i].wallMs, true); v.setUint16(10 + i * 6, laps[i].turnMs, true); }
  return a;
}

// Motor command for a cue stage at time t seconds (firmware cue patterns).
function motorFor(cue, t) {
  if (cue === 3) return 100;
  if (cue === 1) return t % 1 < 0.15 ? 60 : 0;
  if (cue === 2) return t % 0.35 < 0.15 ? 80 : 0;
  if (cue === 4) return t % 2 < 0.08 || (t % 2 > 0.2 && t % 2 < 0.28) ? 60 : 0;
  return 0;
}

export class SwimSimulator {
  constructor({now = () => Date.now(), zones = DEFAULT_ZONES, offsetMs = 3 * LENGTH_MS} = {}) {
    this.now = now; this.zones = {...zones}; this.start = now(); this.offset = offsetMs; this.cue = null;
  }
  elapsed() { return this.now() - this.start + this.offset; }
  newSession() { this.start = this.now(); this.offset = 0; this.cue = null; }
  testCue(stage) { this.cue = {stage, until: this.now() + 3000}; }
  setZones(z) {
    if (!firmwareAcceptsZones(z)) throw new RangeError('Alert distances not accepted.');
    this.zones = {...z};
  }
  // One length every 36 s: the wall approaches from beyond the slow-pulse
  // distance to inside the turn distance, then the swimmer turns away (no echo).
  distance(elapsed = this.elapsed()) {
    const phase = (elapsed % LENGTH_MS) / LENGTH_MS, z = this.zones;
    if (phase >= 0.75) return null;
    const far = Math.min(6000, Math.max(z.rangeMm * 1.8, z.rangeMm + 800)), near = Math.max(80, z.turnMm * 0.4);
    return Math.round(far - (phase / 0.75) * (far - near));
  }
  status() {
    const elapsed = this.elapsed(), t = elapsed / 1000, distanceMm = this.distance(elapsed);
    const stage = stageFor(this.zones, distanceMm), testing = !!this.cue && this.cue.until > this.now();
    return {stage, flags: 1 | 2 | 16 | (testing ? 8 : 0), motor: motorFor(testing ? this.cue.stage : stage, t),
      distanceMm, laps: Math.floor(elapsed / LENGTH_MS), sessionMs: elapsed};
  }
  motion() { return this.motionAt(this.elapsed()); }
  motionAt(elapsed) {
    const t = elapsed / 1000;
    const accel = [0.2 * Math.sin(t * 3), 0.18 * Math.cos(t * 3), 0.97 + 0.13 * Math.sin(t * 3 + 0.4)];
    const gyro = [21 * Math.cos(t * 3), 14 * Math.sin(t * 3 + 0.4), 4 * Math.cos(t * 2)];
    return {ready: true, valid: true, rateX10: 330, samples: Math.floor(elapsed / 20), errors: 0,
      strokes: Math.floor(elapsed / 1800), turns: Math.floor(elapsed / LENGTH_MS), ageMs: Math.floor(t * 13) % 20,
      accelMg: accel.map(x => Math.round(x * 1000)), gyroMdps: gyro.map(x => Math.round(x * 1000))};
  }
  laps() {
    const n = Math.min(200, Math.floor(this.elapsed() / LENGTH_MS));
    return Array.from({length: n}, (_, i) => ({index: i + 1, wallMs: (i + 1) * LENGTH_MS - 1600, turnMs: 1400 + (i % 3) * 230}));
  }
}
