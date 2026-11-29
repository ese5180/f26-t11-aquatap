// Alert-zone editor model: presets, what each cue feels like, metre parsing
// and the geometry of the zone diagram. Pure functions; the rules for valid
// distances live in protocol.mjs (zoneProblems, firmwareAcceptsZones).
import {ZONE_FIELDS, ZONE_LIMITS} from './protocol.mjs';

const freeze = zones => Object.freeze({...zones});
export const PRESETS = Object.freeze([
  Object.freeze({id: 'pool', name: 'Pool', note: 'Factory defaults for lane swimming',
    zones: freeze({rangeMm: 3000, closeMm: 2000, turnMm: 1200, hysteresisMm: 150})}),
  Object.freeze({id: 'bucket', name: 'Bucket test', note: 'Bench check in water at least 30 cm deep',
    zones: freeze({rangeMm: 600, closeMm: 400, turnMm: 200, hysteresisMm: 50})}),
]);
export const DEFAULT_ZONES = PRESETS[0].zones;

// What the swimmer feels in each status stage (firmware swim_policy.c).
export const CUES = Object.freeze([
  Object.freeze({stage: 0, key: 'clear', name: 'No cue', short: 'Clear', pattern: 'Silent while the wall is farther away or there is no echo'}),
  Object.freeze({stage: 1, key: 'range', field: 'rangeMm', name: 'Slow pulse', short: 'Slow', pattern: '150 ms every 1 s at 60 %'}),
  Object.freeze({stage: 2, key: 'close', field: 'closeMm', name: 'Faster pulse', short: 'Faster', pattern: '150 ms every 350 ms at 80 %'}),
  Object.freeze({stage: 3, key: 'turn', field: 'turnMm', name: 'Turn-now buzz', short: 'Turn', pattern: 'Continuous at 100 %, up to 3 s'}),
  Object.freeze({stage: 4, key: 'fault', name: 'Sensor fault', short: 'Fault', pattern: 'Two short ticks every 2 s'}),
]);
export const THRESHOLDS = Object.freeze(['rangeMm', 'closeMm', 'turnMm']);

export function sameZones(a, b) {
  return !!a && !!b && ZONE_FIELDS.every(k => a[k] === b[k]);
}

export function presetFor(z) {
  return PRESETS.find(p => sameZones(p.zones, z))?.id ?? null;
}

// "1.2", "1,20", " .05 " -> whole millimetres; anything else -> NaN.
export function parseMetres(text) {
  const s = String(text ?? '').trim().replace(',', '.');
  if (!/^(\d+\.?\d*|\.\d+)$/.test(s)) return NaN;
  return Math.round(Number(s) * 1000);
}

// Two decimals, or three when the pod holds a value that is not whole centimetres.
export function metresText(mm) {
  return Number.isFinite(mm) ? (mm / 1000).toFixed(mm % 10 ? 3 : 2) : '';
}

export function zonesText(z) {
  return z ? `${metresText(z.rangeMm)} · ${metresText(z.closeMm)} · ${metresText(z.turnMm)} m` : '—';
}

// Diagram scale end (mm): every zone and its hysteresis plus some clear water.
const SCALE_ENDS = [500, 1000, 1500, 2000, 3000, 4000, 5000, 6000];
export function scaleFor(z) {
  const far = Number.isInteger(z?.rangeMm) ? z.rangeMm + (Number.isInteger(z.hysteresisMm) ? z.hysteresisMm : 0) : 3000;
  return SCALE_ENDS.find(end => end >= far * 1.25) ?? 6000;
}

export function scaleTicks(end) {
  const step = end <= 500 ? 100 : end <= 1000 ? 200 : end <= 1500 ? 250 : end <= 3000 ? 500 : 1000;
  const ticks = [];
  for (let mm = 0; mm <= end; mm += step) ticks.push(mm);
  return ticks;
}

// Drag/keyboard resolution for the diagram handles.
export function stepFor(end) {
  return end <= 2000 ? 10 : 50;
}

// Fraction along the diagram: 0 at the far end, 1 at the wall. The swimmer
// moves left to right, so the cues appear in the order they are felt.
export function positionOf(mm, end) {
  return 1 - Math.min(Math.max(mm, 0), end) / end;
}

export function distanceAt(fraction, end) {
  return (1 - Math.min(Math.max(fraction, 0), 1)) * end;
}

// The stage a steady reading starts (stage_for() in swim_policy.c, without the
// hysteresis that holds a stage while backing away).
export function stageFor(z, mm) {
  if (mm == null || !Number.isFinite(mm)) return 0;
  return mm <= z.turnMm ? 3 : mm <= z.closeMm ? 2 : mm <= z.rangeMm ? 1 : 0;
}

// Allowed range for a dragged threshold: its own limits, and far enough from
// its neighbours to leave room for the hysteresis. Neighbours that are not
// valid numbers are ignored.
export function handleRange(field, z, step = 10) {
  let {min, max} = ZONE_LIMITS[field];
  const gap = (Number.isInteger(z.hysteresisMm) && z.hysteresisMm > 0 ? z.hysteresisMm : 0) + step;
  const near = field === 'rangeMm' ? z.closeMm : field === 'closeMm' ? z.turnMm : null;
  const far = field === 'closeMm' ? z.rangeMm : field === 'turnMm' ? z.closeMm : null;
  if (Number.isInteger(near)) min = Math.max(min, near + gap);
  if (Number.isInteger(far)) max = Math.min(max, far - gap);
  return {min, max};
}

// Snapped, clamped value for a threshold handle; the current value when there
// is no room to move.
export function dragValue(field, mm, z, step = 10) {
  const {min, max} = handleRange(field, z, step);
  if (!(min <= max) || !Number.isFinite(mm)) return z[field];
  return Math.min(max, Math.max(min, Math.round(mm / step) * step));
}
