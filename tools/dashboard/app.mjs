// AquaTap Live: views, live status, alert-zone editor, lap log and exports.
// Talks to the pod only through bluetooth.mjs; the demo uses simulator.mjs.
import {STAGES, STAGE_KEYS, ZONE_FIELDS, decodeStatus, decodeMotion, zoneProblems, splits, duration, csv} from './protocol.mjs';
import {AquaTapBLE} from './bluetooth.mjs';
import {PRESETS, DEFAULT_ZONES, CUES, sameZones, presetFor, parseMetres, metresText, zonesText, scaleFor, stepFor, stageFor} from './zones.mjs';
import {SwimSimulator, encodeStatus, encodeMotion} from './simulator.mjs';
import {ZoneDiagram} from './zone-diagram.mjs';

const $ = id => document.getElementById(id);
const $$ = selector => document.querySelectorAll(selector);
const put = (id, text) => { const e = $(id); if (e.textContent !== text) e.textContent = text; };

// ---------- Browser storage ----------
const STORE = 'aquatap-live-v1';
function load(key, fallback) { try { return JSON.parse(localStorage.getItem(`${STORE}:${key}`)) ?? fallback; } catch { return fallback; } }
function persist(key, value) { localStorage.setItem(`${STORE}:${key}`, JSON.stringify(value)); }
let storedPool = load('pool', {length: 25, unit: 'm'});
if (!Number.isFinite(storedPool?.length) || storedPool.length < 1 || storedPool.length > 200 || !['m', 'yd'].includes(storedPool.unit)) storedPool = {length: 25, unit: 'm'};
const storedSessions = load('sessions', []);

// ---------- Bluetooth (or the developer mock: index.html?mock) ----------
const params = new URLSearchParams(location.search);
const mockMode = params.has('mock');
let bluetooth = globalThis.navigator?.bluetooth;
if (mockMode) {
  const {createMockBluetooth} = await import('./tests/mock-bluetooth.mjs');
  const failZones = params.get('mock');
  bluetooth = createMockBluetooth({failZones: ['reject', 'flash', 'mismatch'].includes(failZones) ? failZones : null});
}
const ble = new AquaTapBLE(bluetooth);

const state = {
  mode: 'offline', connection: 'disconnected', view: 'live',
  status: null, motion: null, laps: [], zones: null, zonesReadAt: 0,
  firmware: '—', name: 'No device connected', pool: storedPool,
  series: [], axis: 'accel', updated: 0, motionUpdated: 0,
  recording: false, recorded: [], saved: Array.isArray(storedSessions) ? storedSessions : [],
  syncing: false, syncPromise: null, syncedAt: 0, busy: false, cue: null,
};
// Zone editor: the draft is the source of truth; text keeps what was typed.
const editor = {draft: {...DEFAULT_ZONES}, text: {}, edited: false, touched: new Set(), attempted: false,
  end: scaleFor(DEFAULT_ZONES), save: {state: 'idle'}};
const INPUT = {rangeMm: 'rangeInput', closeMm: 'closeInput', turnMm: 'turnInput', hysteresisMm: 'hysteresisInput'};
const SHORT = {rangeMm: 'range', closeMm: 'close', turnMm: 'turn', hysteresisMm: 'hysteresis'};

let sim = null, demoTimer = null, toastTimer = null, syncTimer = null, log = [];
const isDemo = () => state.mode === 'demo';
const simulated = () => isDemo() || mockMode;
const active = () => isDemo() || state.connection === 'connected';
const source = () => isDemo() ? 'demo' : mockMode ? 'mock' : 'bluetooth';
const number = (n, digits = 0) => n == null || !Number.isFinite(n) ? '—' : Number(n).toLocaleString(undefined, {minimumFractionDigits: digits, maximumFractionDigits: digits});
const clock = t => new Date(t).toLocaleTimeString(undefined, {hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit'});
const dateLabel = t => new Date(t).toLocaleString(undefined, {month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit'});
const icon = name => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`;

// ---------- Feedback ----------
function toast(message) {
  put('toast', message); $('toast').hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { $('toast').hidden = true; }, 4200);
}
function event(message, error = false) {
  log.unshift({time: clock(Date.now()), message, error}); log = log.slice(0, 120);
  $('eventLog').replaceChildren(...log.map(row => {
    const li = document.createElement('li'), t = document.createElement('time'), text = document.createElement('span');
    t.textContent = row.time; text.textContent = row.message; li.className = row.error ? 'error' : ''; li.append(t, text);
    return li;
  }));
}
function fail(error) {
  if (error?.name === 'NotFoundError' && /cancel|chosen|selected/i.test(error.message)) { toast('No device selected. Connect whenever you’re ready.'); return; }
  let message = error?.message || String(error);
  if (error?.help) message += ` ${error.help}`;
  else if (error?.name === 'SecurityError' || error?.name === 'NotAllowedError') message = 'Bluetooth access is blocked. Open this page in its own Chrome or Edge tab, then use Connect AquaTap and allow the device.';
  else if (error?.name === 'NetworkError' || /GATT|pair/i.test(message)) message += ' Keep the board nearby, accept any pairing prompt, and disconnect other apps using its Bluetooth connection.';
  put('errorText', message); $('errorBanner').hidden = false; event(message, true); toast(message);
}

// ---------- Views ----------
const VIEWS = {live: 'Live', zones: 'Alert zones', session: 'Session', device: 'Device'};
function showView(name, moveFocus = false) {
  state.view = VIEWS[name] ? name : 'live';
  for (const section of $$('.view')) section.hidden = section.dataset.view !== state.view;
  for (const link of $$('[data-view-link]')) {
    if (link.dataset.viewLink === state.view) link.setAttribute('aria-current', 'page'); else link.removeAttribute('aria-current');
  }
  put('viewTitle', VIEWS[state.view]);
  document.title = state.view === 'live' ? 'AquaTap Live' : `${VIEWS[state.view]} · AquaTap Live`;
  if (moveFocus) { window.scrollTo({top: 0}); $('main').focus({preventScroll: true}); }
  render();
}
window.addEventListener('hashchange', () => { const name = location.hash.slice(1); if (VIEWS[name]) showView(name, true); });

// ---------- Rendering ----------
function chip(id, text, key) { const e = $(id); put(id, text); e.className = `stage-chip${e.classList.contains('small') ? ' small' : ''}${key ? ` ${key}` : ''}`; }
function setHealth(key, label, kind) { for (const e of $$(`[data-health="${key}"]`)) { if (e.textContent !== label) e.textContent = label; e.className = `pill ${kind}`; } }
function distanceFor(s = state.status, pool = state.pool) { return s ? s.laps * pool.length : null; }
function paceFor(laps = state.laps, pool = state.pool) {
  const valid = laps.filter(l => l.wallMs >= 0);
  return valid.length ? valid.at(-1).wallMs / (valid.length * pool.length) * 100 : null;
}
function fastestSplit() {
  const values = splits(state.laps).map(l => l.splitMs).filter(x => x != null && x > 0);
  return values.length ? Math.min(...values) : null;
}
const fresh = () => active() && Date.now() - state.updated < 4500;
const cuePlaying = () => !!state.cue && state.cue.until > Date.now();

function controls() {
  const on = active() && !state.busy, saving = editor.save.state === 'saving';
  for (const id of ['recordBtn', 'newSessionBtn', 'speakBtn']) $(id).disabled = !on;
  $('syncLapsBtn').disabled = !on || state.syncing;
  $('syncLapsBtn').classList.toggle('busy', state.syncing);
  $('saveSessionBtn').disabled = !on || simulated();
  $('exportBtn').disabled = !state.status;
  $('readZonesBtn').disabled = !on || saving;
  for (const b of $$('[data-cue], [data-stop-cue]')) b.disabled = !on;
  const connecting = ['choosing', 'connecting', 'reconnecting'].includes(state.connection) && !isDemo();
  $('demoBtn').hidden = state.connection === 'connected' || connecting || isDemo() || mockMode;
  $('demoBanner').hidden = !isDemo();
  $('mockBanner').hidden = !mockMode;
  const connect = $('connectBtn'), connected = state.connection === 'connected';
  connect.disabled = connecting;
  connect.classList.toggle('primary', !connected); connect.classList.toggle('secondary', connected);
  connect.querySelector('span').textContent = connected ? 'Disconnect' : state.connection === 'choosing' ? 'Choose device…'
    : state.connection === 'connecting' ? 'Connecting…' : state.connection === 'reconnecting' ? 'Reconnecting…' : 'Connect AquaTap';
  $('connectionPill').className = `connection${isDemo() ? ' demo' : connected ? ' connected' : connecting ? ' busy' : ''}`;
  put('connectionText', isDemo() ? 'Demo device' : connected ? state.name : connecting ? (state.connection === 'reconnecting' ? 'Reconnecting' : 'Connecting') : 'Not connected');
  put('connectionValue', isDemo() ? 'Demo (simulated)' : connected ? (mockMode ? 'Developer mock (simulated)' : 'Connected, encrypted') : connecting ? 'Connecting' : 'Not connected');
  $('recordBtn').classList.toggle('recording', state.recording);
  $('recordBtn').querySelector('span:last-child').textContent = state.recording ? 'Stop recording' : 'Record';
}

function distanceHint(s, live, isFresh) {
  if (!s) return live ? 'Waiting for the first sonar reading…' : 'Connect AquaTap to start receiving sonar readings.';
  if (!live) return 'Last reading. AquaTap is disconnected.';
  if (!isFresh) return 'Telemetry paused. Waiting for a fresh update.';
  if (s.stage === 4) return 'No recent sonar reply. The pod is playing its fault cue.';
  if (s.distanceMm == null) return 'No echo: the sensor works but sees no wall. That’s normal out of the water.';
  if (s.testCue) return 'Cue preview playing. Normal alerts resume afterwards.';
  return 'Live distance to the surface in front of the sensor.';
}

function cueName(s) {
  if (!s) return '—';
  if (s.testCue) return state.cue && state.cue.stage > 0 && cuePlaying() ? `Preview: ${CUES[state.cue.stage].name}` : 'Preview';
  return CUES[s.stage].name;
}

function renderLive() {
  const s = state.status, live = active(), isFresh = fresh();
  put('distanceValue', s?.distanceMm != null ? number(s.distanceMm / 1000, 2) : '—');
  $('distanceValue').parentElement.classList.toggle('stale', !!s && !isFresh);
  $('distanceValue').parentElement.classList.toggle('empty', s?.distanceMm == null);
  chip('stageChip', s ? STAGES[s.stage] : live ? 'Waiting for data' : 'Waiting for AquaTap', s ? STAGE_KEYS[s.stage] : '');
  put('distanceHint', distanceHint(s, live, isFresh));
  put('sonarText', !s ? '—' : s.stage === 4 ? 'No response' : s.distanceMm == null ? 'No echo' : 'Ranging');
  put('motorText', s ? `${s.motor} %` : '—');
  $('motorMeter').style.width = `${s ? s.motor : 0}%`;
  put('cueText', cueName(s));
  put('lapsValue', s ? number(s.laps) : '—');
  const swum = distanceFor();
  put('swimDistance', s ? `${number(swum, swum % 1 ? 1 : 0)} ${state.pool.unit}` : '—');
  put('poolSummary', `${number(state.pool.length, state.pool.length % 1 ? 1 : 0)} ${state.pool.unit} pool`);
  put('timeValue', s ? duration(s.sessionMs) : '—');
  const pace = paceFor();
  put('paceValue', pace == null ? '—' : `${duration(pace)} /100 ${state.pool.unit}`);
  put('liveLede', isDemo() ? 'Exploring with simulated readings.' : live ? `Connected to ${state.name}. Readings update automatically.` : 'Connect AquaTap to see live sonar readings, cues and motion.');
  if (state.view === 'live') {
    const zones = state.zones ?? DEFAULT_ZONES;
    liveDiagram.update({zones, end: scaleFor(zones), liveMm: isFresh ? s?.distanceMm : null, liveStage: s?.stage, muted: !state.zones});
  }
  put('liveZonesNote', state.zones ? `Alert distances on the pod: slow ${metresText(state.zones.rangeMm)} · faster ${metresText(state.zones.closeMm)} · turn ${metresText(state.zones.turnMm)} m` : 'Pool defaults shown. Connect to read your pod’s alert distances.');
  const top = $('topLive');
  top.hidden = !s || state.view === 'live';
  if (!top.hidden) { put('topLiveValue', s.distanceMm != null ? `${number(s.distanceMm / 1000, 2)} m` : 'No echo'); chip('topLiveStage', CUES[s.stage].short, STAGE_KEYS[s.stage]); }
}

function renderHealth() {
  const s = state.status, m = state.motion, live = active(), isFresh = fresh();
  const imuFresh = live && Date.now() - state.motionUpdated < 2500 && m?.valid;
  setHealth('sonar', !live ? 'Offline' : !s ? 'Waiting' : !isFresh ? 'Stale' : s.stage === 4 ? 'No response' : s.distanceMm == null ? 'No echo' : 'Ranging',
    !live || !s ? 'neutral' : !isFresh || !s.sonarOk ? 'bad' : s.distanceMm == null ? 'warn' : 'good');
  setHealth('haptic', !live ? 'Offline' : !s ? 'Waiting' : !isFresh ? 'Stale' : s.hapticOk ? 'Ready' : 'Not responding', !live || !s ? 'neutral' : isFresh && s.hapticOk ? 'good' : 'bad');
  setHealth('imu', !live ? 'Offline' : !m ? 'Waiting' : imuFresh ? 'Fresh readings' : 'Stale or invalid', !live || !m ? 'neutral' : imuFresh ? 'good' : 'bad');
  setHealth('log', !s ? 'Waiting' : s.logFull ? 'Full: 200 entries' : 'Logging', !s ? 'neutral' : s.logFull ? 'warn' : 'good');
}

function renderMotion() {
  const m = state.motion, live = active(), imuFresh = live && Date.now() - state.motionUpdated < 2500 && m?.valid;
  put('strokesValue', m ? number(m.strokes) : '—'); put('rateValue', m ? number(imuFresh ? m.rate : 0, 1) : '—'); put('turnsValue', m ? number(m.turns) : '—');
  const values = m ? (state.axis === 'accel' ? m.accel : m.gyro) : null;
  ['X', 'Y', 'Z'].forEach((axis, i) => put(`axis${axis}`, values ? number(values[i], state.axis === 'accel' ? 3 : 1) : '—'));
  for (const e of $$('.axis-unit')) e.textContent = state.axis === 'accel' ? 'g' : '°/s';
  $('chartEmpty').hidden = state.series.length > 1;
  if (state.view === 'live') drawChart();
}

function drawChart() {
  const history = state.series, key = state.axis, now = active() ? Date.now() : (state.motionUpdated || Date.now());
  let extent = key === 'accel' ? 1.5 : 30;
  for (const s of history) for (const value of s[key]) extent = Math.max(extent, Math.abs(value) * 1.12);
  extent = Math.ceil(extent * 2) / 2;
  put('chartHigh', `+${number(extent, extent % 1 ? 1 : 0)}`); put('chartLow', `−${number(extent, extent % 1 ? 1 : 0)}`);
  const recent = history.filter(p => p.time >= now - 24000);
  for (let a = 0; a < 3; a++) {
    const path = recent.map((p, i) => `${i ? 'L' : 'M'}${(40 + Math.max(0, Math.min(1, (p.time - now + 24000) / 24000)) * 600).toFixed(1)},${(80 - p[key][a] / extent * 60).toFixed(1)}`).join(' ');
    $(`line${['X', 'Y', 'Z'][a]}`).setAttribute('d', path);
  }
}

function renderCues() {
  const playing = cuePlaying(), stage = playing ? state.cue.stage : null;
  for (const b of $$('[data-cue]')) b.classList.toggle('playing', playing && Number(b.dataset.cue) === stage);
  const remaining = playing ? Math.max(1, Math.ceil((state.cue.until - Date.now()) / 1000)) : 0;
  const text = !playing ? 'Normal alerts resume after a preview.' : stage === 0 ? `Preview stopped. Alerts resume in ${remaining} s.` : `Playing ${CUES[stage].name.toLowerCase()} · ${remaining} s`;
  for (const e of $$('[data-cue-status]')) { if (e.textContent !== text) e.textContent = text; e.classList.toggle('active', playing); }
}

// ----- Alert-zone editor -----
function zonesDirty() { return state.zones ? !sameZones(editor.draft, state.zones) : editor.edited; }
function syncInputs() { for (const f of ZONE_FIELDS) $(INPUT[f]).value = editor.text[f] ?? ''; }
function loadDraft(z) {
  editor.draft = {...z};
  for (const f of ZONE_FIELDS) editor.text[f] = metresText(z[f]);
  Object.assign(editor, {edited: false, attempted: false, end: scaleFor(z)});
  editor.touched.clear(); syncInputs();
}
function draftChanged(field) {
  editor.edited = true; editor.touched.add(field);
  if (editor.save.state !== 'saving') editor.save = {state: 'idle'};
}

function zoneStatus(problems, dirty) {
  const s = editor.save, h = z => `hysteresis ${metresText(z.hysteresisMm)} m`;
  if (s.state === 'saving') return ['busy', 'refresh', 'Saving to AquaTap, then reading the distances back…'];
  if (s.state === 'failed') return ['bad', 'alert', s.message];
  if (s.state === 'warn') return ['warn', 'alert', s.message];
  if (dirty && problems.length && editor.attempted) return ['bad', 'alert', problems.length === 1 ? 'Fix the highlighted distance to save.' : `Fix the ${problems.length} highlighted distances to save.`];
  if (dirty) return ['', 'info', active() ? 'Unsaved changes.' : 'Unsaved changes. Connect AquaTap, then save them to the pod.'];
  if (s.state === 'confirmed' && sameZones(s.zones, state.zones))
    return ['ok', 'check', `${isDemo() ? 'Saved on the demo pod' : 'Saved and confirmed'}: AquaTap read back ${zonesText(s.zones)}, ${h(s.zones)} (${clock(s.at)}).`];
  if (state.zones) return ['ok', 'check', 'These are the distances on AquaTap.'];
  return ['', 'info', active() ? 'Reading alert distances from AquaTap…' : 'Connect AquaTap to load and save its alert distances.'];
}

function renderZones() {
  const z = editor.draft, problems = zoneProblems(z), dirty = zonesDirty(), saving = editor.save.state === 'saving';
  const shown = problems.filter(p => editor.attempted || editor.touched.has(p.field) || p.related.some(r => editor.touched.has(r)));
  const messages = new Map(shown.map(p => [p.field, p.message]));
  const invalid = new Set(shown.flatMap(p => [p.field, ...p.related]));
  for (const f of ZONE_FIELDS) {
    const input = $(INPUT[f]), was = state.zones && z[f] !== state.zones[f] ? `On AquaTap: ${metresText(state.zones[f])} m` : '';
    input.setAttribute('aria-invalid', String(invalid.has(f)));
    input.readOnly = saving;
    put(`${SHORT[f]}Msg`, messages.get(f) ?? '');
    put(`${SHORT[f]}Was`, was);
    input.closest('.zone-row').classList.toggle('changed', !!was);
  }
  const preset = presetFor(z);
  for (const b of $$('[data-preset]')) { b.setAttribute('aria-pressed', String(b.dataset.preset === preset)); b.disabled = saving; }
  $('presetCustom').hidden = !!preset;
  put('deviceZonesText', state.zones
    ? `${active() ? 'On AquaTap' : 'Last read from AquaTap'}: ${zonesText(state.zones)}, hysteresis ${metresText(state.zones.hysteresisMm)} m · read ${clock(state.zonesReadAt)}`
    : active() ? 'Reading from AquaTap…' : 'Not read from AquaTap yet. You can prepare distances now and save them once connected.');

  const [kind, iconName, text] = zoneStatus(problems, dirty), status = $('zoneStatus');
  status.className = `save-status${kind ? ` ${kind}` : ''}`;
  if (status.dataset.text !== text) { status.dataset.text = text; status.innerHTML = icon(iconName); status.append(text); }
  // Offline, the button connects first; the draft survives the connection and is saved with a second click.
  const save = $('saveZonesBtn'), connecting = ['choosing', 'connecting', 'reconnecting'].includes(state.connection) && !isDemo();
  save.disabled = state.busy || saving || connecting || !dirty;
  save.classList.toggle('busy', saving); save.setAttribute('aria-busy', String(saving));
  save.querySelector('span').textContent = isDemo() ? 'Save to demo pod' : active() ? 'Save to AquaTap' : 'Connect to save';
  $('revertZonesBtn').disabled = saving || !(dirty || editor.edited);

  const s = state.status, isFresh = fresh(), mm = isFresh ? s?.distanceMm ?? null : null;
  const draftOk = !problems.length;
  if (state.view === 'zones') {
    editorDiagram.update({zones: z, end: editor.end, step: stepFor(editor.end), liveMm: mm, invalid: problems.length > 0, disabled: saving,
      liveStage: mm == null ? null : draftOk ? stageFor(z, mm) : s.stage});
  }
  put('checkDistance', mm != null ? number(mm / 1000, 2) : '—');
  $('checkDistance').parentElement.classList.toggle('stale', !!s && !isFresh);
  $('checkDistance').parentElement.classList.toggle('empty', mm == null);
  chip('checkStage', s ? STAGES[s.stage] : '', s ? STAGE_KEYS[s.stage] : '');
  $('checkStage').hidden = !s;
  put('checkHint', !active() ? 'Connect AquaTap, then move a flat plate toward the sensor under water. The marker on the diagram follows the reading.'
    : !s ? 'Waiting for the first reading…' : !isFresh ? 'Telemetry paused. Waiting for a fresh update.'
    : s.stage === 4 ? 'No sonar data. Check the sensor’s 5 V supply and its wiring.'
    : s.distanceMm == null ? 'No echo. Put the sensor under water and point it at a flat surface.'
    : s.testCue ? 'A cue preview is playing.' : `The pod is playing: ${CUES[s.stage].name.toLowerCase()}.`);
  const draftCue = dirty && draftOk && mm != null ? CUES[stageFor(z, mm)] : null;
  $('checkDraft').hidden = !draftCue;
  if (draftCue) put('checkDraft', `With your unsaved distances, this reading would play: ${draftCue.name.toLowerCase()}.`);
}

function renderSession() {
  const s = state.status, pace = paceFor(), swum = distanceFor();
  put('sumLengths', s ? number(s.laps) : '—');
  put('sumDistance', s ? `${number(swum, swum % 1 ? 1 : 0)} ${state.pool.unit}` : '—');
  put('sumTime', s ? duration(s.sessionMs) : '—');
  put('sumPace', pace == null ? '—' : `${duration(pace)} /100 ${state.pool.unit}`);
  put('sumFastest', duration(fastestSplit()));
}

function renderDevice() {
  const m = state.motion, live = active();
  put('deviceName', state.name); put('firmwareValue', state.firmware);
  put('lastUpdate', state.updated ? `${live ? 'Updated' : 'Last received'} ${clock(state.updated)}` : 'Waiting for data');
  put('samplesValue', m ? `${number(m.samples)} / ${number(m.errors)}` : '— / —');
  put('ageValue', m?.ageMs != null ? `${m.ageMs} ms` : '—');
  put('recordedValue', number(state.recorded.length));
}

function render() {
  renderLive(); renderHealth(); renderMotion(); renderCues(); renderZones(); renderSession(); renderDevice(); controls();
}

// ---------- Incoming data ----------
function receiveStatus(s) {
  const before = state.status;
  if (before && s.sessionMs + 500 < before.sessionMs) { state.laps = []; state.series = []; event('A new session started on AquaTap.'); renderLaps(); }
  if (before && before.stage !== s.stage) event(`Wall state: ${STAGES[s.stage]}.`);
  if (before && before.laps !== s.laps) event(`Length count: ${s.laps}.`);
  state.status = s; state.updated = Date.now();
  put('rawStatus', JSON.stringify({stage: STAGE_KEYS[s.stage], flags: `0x${s.flags.toString(16).padStart(2, '0')}`, motor_percent: s.motor, distance_mm: s.distanceMm, laps: s.laps, session_ms: s.sessionMs}));
  if (before && before.laps !== s.laps && state.connection === 'connected') { clearTimeout(syncTimer); syncTimer = setTimeout(() => syncLaps(true), 300); }
  render();
}

function receiveMotion(m) {
  state.motion = m; state.motionUpdated = Date.now();
  if (m.valid) { state.series.push({time: Date.now(), accel: m.accel, gyro: m.gyro}); state.series = state.series.filter(p => p.time >= Date.now() - 24000).slice(-140); }
  put('rawMotion', JSON.stringify({flags: `0x${m.flags.toString(16)}`, samples: m.samples, errors: m.errors, age_ms: m.ageMs, accel_mg: m.accelMg, gyro_mdps: m.gyroMdps, stroke_candidates: m.strokes, turn_candidates: m.turns, rate: m.rate}));
  if (state.recording) {
    const s = state.status;
    state.recorded.push({time: new Date().toISOString(), source: source(), sessionMs: s?.sessionMs ?? null, distanceMm: s?.distanceMm ?? null,
      stage: s ? STAGE_KEYS[s.stage] : '', motor: s?.motor ?? null, laps: s?.laps ?? null, ...m});
    if (state.recorded.length >= 18000) { state.recording = false; toast('Recording limit reached. Export your readings to keep them.'); event('Recording stopped at 18,000 dashboard snapshots.'); }
  }
  render();
}

function receiveZones(z) {
  const keepDraft = editor.edited && !(state.zones && sameZones(editor.draft, state.zones));
  state.zones = {...z}; state.zonesReadAt = Date.now();
  put('rawZones', JSON.stringify({range_mm: z.rangeMm, close_mm: z.closeMm, turn_mm: z.turnMm, hysteresis_mm: z.hysteresisMm}));
  if (!keepDraft) loadDraft(z);
  render();
}

ble.addEventListener('status', e => { if (state.mode === 'live') receiveStatus(e.detail); });
ble.addEventListener('motion', e => { if (state.mode === 'live') receiveMotion(e.detail); });
ble.addEventListener('zones', e => { if (state.mode === 'live') receiveZones(e.detail); });
ble.addEventListener('notice', e => { toast(e.detail); event(e.detail); });
ble.addEventListener('progress', e => { if (state.mode === 'live') event(e.detail); });
ble.addEventListener('error', e => { if (state.mode === 'live') fail(e.detail); });
ble.addEventListener('connection', e => {
  if (state.mode !== 'live') return;
  const d = e.detail; state.connection = d.state;
  if (d.name) state.name = d.name;
  if (d.firmware) state.firmware = d.firmware;
  if (d.state === 'connected') {
    event(`Connected to ${state.name}. Encrypted swim data is available.`); $('errorBanner').hidden = true;
    toast('AquaTap connected. Live readings are ready.'); syncLaps(true);
  }
  if (d.state === 'reconnecting') event('Bluetooth link lost. Trying to reconnect.');
  if (d.state === 'disconnected') { state.recording = false; event('Bluetooth disconnected. Last readings stay visible.'); }
  render();
});

$('connectBtn').addEventListener('click', () => {
  if (state.connection === 'connected' && !isDemo()) { ble.disconnect(); return; }
  if (isDemo()) stopDemo();
  Object.assign(state, {mode: 'live', status: null, motion: null, laps: [], series: [], updated: 0, motionUpdated: 0, firmware: '—', recording: false, recorded: [], zones: null, cue: null, syncedAt: 0});
  editor.save = {state: 'idle'};
  renderLaps(); render();
  // Keep requestDevice() in the click's call stack: it needs user activation.
  ble.connect().catch(error => { state.connection = 'disconnected'; render(); fail(error); });
});

// ---------- Alert-zone editor events ----------
const liveDiagram = new ZoneDiagram($('liveDiagram'));
const editorDiagram = new ZoneDiagram($('editorDiagram'), {
  interactive: true,
  onInput(field, value) {
    editor.draft[field] = value; editor.text[field] = metresText(value); $(INPUT[field]).value = editor.text[field];
    draftChanged(field); render();
  },
  // Grow the scale when a marker reaches its far end; other changes keep the scale steady.
  onCommit() {
    const end = scaleFor(editor.draft);
    if (end > editor.end && Number.isInteger(editor.draft.rangeMm) && editor.draft.rangeMm >= editor.end * 0.9) { editor.end = end; render(); }
  },
});
for (const field of ZONE_FIELDS) {
  const input = $(INPUT[field]);
  input.addEventListener('input', () => {
    editor.text[field] = input.value; editor.draft[field] = parseMetres(input.value);
    if (field !== 'turnMm' && Number.isInteger(editor.draft.rangeMm) && editor.draft.rangeMm <= 6000) editor.end = scaleFor(editor.draft);
    draftChanged(field); render();
  });
  input.addEventListener('change', () => {
    if (Number.isFinite(editor.draft[field])) { editor.text[field] = metresText(editor.draft[field]); input.value = editor.text[field]; }
  });
}
for (const preset of PRESETS) {
  for (const e of $$(`[data-preset-values="${preset.id}"]`)) e.textContent = `${zonesText(preset.zones)} · ${metresText(preset.zones.hysteresisMm)} m`;
}
for (const button of $$('[data-preset]')) {
  button.addEventListener('click', () => {
    const preset = PRESETS.find(p => p.id === button.dataset.preset);
    editor.draft = {...preset.zones};
    for (const f of ZONE_FIELDS) editor.text[f] = metresText(preset.zones[f]);
    Object.assign(editor, {edited: true, attempted: false, end: scaleFor(preset.zones), save: {state: 'idle'}});
    editor.touched.clear(); syncInputs(); render();
  });
}
$('revertZonesBtn').addEventListener('click', () => { loadDraft(state.zones ?? DEFAULT_ZONES); editor.save = {state: 'idle'}; render(); });
$('readZonesBtn').addEventListener('click', async () => {
  if (!active() || state.busy) return;
  try {
    if (isDemo()) receiveZones(sim.zones); else await ble.readZones();
    if (editor.save.state !== 'warn') editor.save = {state: 'idle'};
    event(`${isDemo() ? 'Demo: ' : ''}Read alert distances: ${zonesText(state.zones)}, hysteresis ${metresText(state.zones.hysteresisMm)} m.`);
    toast('Alert distances read from AquaTap.'); render();
  } catch (error) { fail(error); }
});
$('zoneForm').addEventListener('submit', async e => {
  e.preventDefault();
  // Still inside the click, so the browser lets the connect button open its device picker.
  if (!active()) { if (zonesDirty()) $('connectBtn').click(); return; }
  if (state.busy || editor.save.state === 'saving') return;
  const problems = zoneProblems(editor.draft);
  if (problems.length) { editor.attempted = true; render(); $(INPUT[problems[0].field]).focus(); return; }
  if (!zonesDirty()) return;
  const z = {...editor.draft};
  editor.save = {state: 'saving'}; state.busy = true; render();
  try {
    let confirmed;
    if (isDemo()) { await new Promise(resolve => setTimeout(resolve, 450)); sim.setZones(z); confirmed = {...sim.zones}; receiveZones(confirmed); }
    else confirmed = await ble.setZones(z);
    loadDraft(confirmed);
    editor.save = {state: 'confirmed', zones: confirmed, at: Date.now()};
    toast(isDemo() ? 'Demo pod updated.' : 'Alert distances saved and confirmed on AquaTap.');
    event(`${isDemo() ? 'Demo: ' : ''}Alert distances saved and read back: ${zonesText(confirmed)}, hysteresis ${metresText(confirmed.hysteresisMm)} m.`);
  } catch (error) {
    if (!error.code) { editor.save = {state: 'failed', message: `Not saved. ${error.message}`}; fail(error); }
    else {
      editor.save = {state: ['not-saved', 'unconfirmed'].includes(error.code) ? 'warn' : 'failed', message: error.message};
      event(`Alert distances: ${error.message}${error.readBack ? ` AquaTap reports ${zonesText(error.readBack)}, hysteresis ${metresText(error.readBack.hysteresisMm)} m.` : ''}`, true);
      toast(error.message);
    }
  } finally { state.busy = false; render(); }
});

// ---------- Cue previews ----------
async function playCue(stage) {
  if (!active() || state.busy) return;
  try {
    if (isDemo()) sim.testCue(stage); else await ble.testCue(stage);
    state.cue = {stage, until: Date.now() + 3000};
    event(`${isDemo() ? 'Demo: ' : ''}${stage === 0 ? 'Stopped the cue preview.' : `Playing a 3-second ${CUES[stage].name.toLowerCase()} preview.`}`);
    render();
  } catch (error) { fail(error); }
}
for (const b of $$('[data-cue]')) b.addEventListener('click', () => playCue(Number(b.dataset.cue)));
for (const b of $$('[data-stop-cue]')) b.addEventListener('click', () => playCue(0));

// ---------- Motion ----------
function setAxis(axis) {
  state.axis = axis;
  for (const [id, key] of [['accelTab', 'accel'], ['gyroTab', 'gyro']]) $(id).setAttribute('aria-pressed', String(axis === key));
  render();
}
$('accelTab').addEventListener('click', () => setAxis('accel'));
$('gyroTab').addEventListener('click', () => setAxis('gyro'));
$('recordBtn').addEventListener('click', () => {
  if (!active()) return;
  state.recording = !state.recording;
  if (state.recording && state.recorded.length >= 18000) state.recorded = [];
  event(`${isDemo() ? 'Demo: ' : ''}Readings recording ${state.recording ? 'started' : 'stopped'}.`);
  toast(state.recording ? 'Recording dashboard snapshots. Export them before leaving this page.' : `${number(state.recorded.length)} snapshots ready to export.`);
  render();
});

// ---------- Lap log and sessions ----------
function renderLaps() {
  const body = $('lapsBody'), values = splits(state.laps);
  const valid = values.map(l => l.splitMs).filter(x => x != null && x > 0), slowest = valid.length ? Math.max(...valid) : 0, fastest = fastestSplit();
  body.replaceChildren();
  if (!values.length) {
    const cell = body.insertRow().insertCell();
    cell.colSpan = 5; cell.className = 'empty-cell';
    cell.textContent = active() ? 'No completed lengths in this session yet.' : 'Connect your AquaTap, then sync its lap log.';
  }
  for (const lap of values) {
    const row = body.insertRow();
    row.insertCell().textContent = String(lap.index).padStart(2, '0');
    row.insertCell().textContent = duration(lap.wallMs);
    row.insertCell().textContent = duration(lap.splitMs);
    const bar = document.createElement('span'), fill = document.createElement('span');
    bar.className = `split-bar${lap.splitMs != null && lap.splitMs === fastest ? ' fastest' : ''}`;
    fill.style.width = lap.splitMs > 0 && slowest ? `${(lap.splitMs / slowest * 100).toFixed(1)}%` : '0%';
    bar.append(fill); row.insertCell().append(bar);
    row.insertCell().textContent = `${(lap.turnMs / 1000).toFixed(2)} s`;
  }
  put('lapCountLabel', `${values.length} ${values.length === 1 ? 'length' : 'lengths'}`);
  put('syncInfo', state.status?.logFull ? 'The 200-entry lap log is full; the pod keeps counting lengths.'
    : state.laps.length ? `${simulated() ? 'Simulated log' : 'Synced from AquaTap'} · ${dateLabel(state.syncedAt || Date.now())}`
    : 'The pod keeps up to 200 lap entries in memory until it restarts.');
  render();
}

function syncLaps(silent = false) {
  if (!active()) return Promise.resolve(false);
  if (state.syncPromise) return state.syncPromise;
  state.syncing = true; controls();
  state.syncPromise = Promise.resolve().then(async () => {
    state.laps = isDemo() ? sim.laps() : await ble.readLaps();
    state.syncedAt = Date.now(); renderLaps();
    if (!silent) toast(`${state.laps.length} lap entries synced.`);
    if (!silent || state.laps.length) event(`${isDemo() ? 'Demo: ' : ''}Synced ${state.laps.length} lap entries.`);
    return true;
  }).catch(error => { fail(error); return false; })
    .finally(() => { state.syncing = false; state.syncPromise = null; controls(); });
  return state.syncPromise;
}
$('syncLapsBtn').addEventListener('click', () => syncLaps(false));

function snapshot() {
  return {format: 1, source: source(), savedAt: new Date().toISOString(), device: state.name, firmware: state.firmware, pool: {...state.pool},
    status: state.status ? {...state.status} : null, motion: state.motion ? {...state.motion} : null, zones: state.zones ? {...state.zones} : null,
    laps: state.laps.map(x => ({...x})), motionMetrics: 'Prototype candidates, not validated stroke or turn classifications.'};
}
async function saveSnapshot(silent = false) {
  if (!state.status) throw new Error('No session data is available.');
  if (simulated()) throw new Error('Simulated sessions cannot be saved as real swims. Use Export for a marked file.');
  if (!await syncLaps(true)) throw new Error('The lap log could not be synced, so the session has not been saved or reset.');
  // A failed sync may show its error; do not silently archive an incomplete log.
  if (state.status.laps > 0 && state.laps.length < Math.min(state.status.laps, 200)) throw new Error('Sync the lap log successfully before saving this session.');
  const item = snapshot(), updated = [item, ...state.saved].slice(0, 30);
  persist('sessions', updated); state.saved = updated; renderSaved();
  event('Session snapshot saved in this browser.'); if (!silent) toast('Session snapshot saved.');
  return item;
}
$('saveSessionBtn').addEventListener('click', () => saveSnapshot().catch(fail));

function download(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], {type})), a = document.createElement('a');
  a.href = url; a.download = name; document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}
const exportName = suffix => `aquatap-${simulated() ? `${source()}-` : ''}${new Date().toISOString().slice(0, 19).replaceAll(':', '-')}.${suffix}`;

function renderSaved() {
  const list = $('savedSessions'), items = state.saved.filter(item => item?.status && item.pool && item.savedAt);
  put('savedCount', items.length ? `${items.length} saved` : 'None yet');
  if (!items.length) { const p = document.createElement('p'); p.className = 'empty-note'; p.textContent = 'Saved swim snapshots appear here.'; list.replaceChildren(p); return; }
  list.replaceChildren(...items.map(item => {
    const row = document.createElement('div'), text = document.createElement('div'), title = document.createElement('h4'), stats = document.createElement('p'), button = document.createElement('button');
    row.className = 'saved-item'; title.textContent = dateLabel(item.savedAt);
    stats.textContent = `${item.status.laps} lengths · ${number(item.status.laps * item.pool.length)} ${item.pool.unit} · ${duration(item.status.sessionMs)}`;
    button.type = 'button'; button.className = 'button small ghost'; button.innerHTML = `${icon('download')}Export`;
    button.setAttribute('aria-label', `Export the snapshot from ${dateLabel(item.savedAt)}`);
    button.addEventListener('click', () => download(`aquatap-session-${item.savedAt.slice(0, 10)}.json`, JSON.stringify(item, null, 2), 'application/json'));
    text.append(title, stats); row.append(text, button);
    return row;
  }));
}

$('newSessionBtn').addEventListener('click', () => {
  if (!active()) return;
  put('confirmNewSession', simulated() ? 'Start new session' : 'Save and start new');
  put('resetText', simulated() ? 'This resets the simulated session. No snapshot is saved.' : 'This resets the pod’s lap log, session timer and motion candidate counts. The current session is synced and saved in this browser first.');
  $('resetDialog').showModal();
});
$('confirmNewSession').addEventListener('click', async () => {
  if (!active() || state.busy) return;
  state.busy = true; $('confirmNewSession').disabled = true; controls();
  try {
    if (isDemo()) sim.newSession();
    else { if (!simulated()) await saveSnapshot(true); await ble.newSession(); }
    state.laps = []; state.series = []; state.syncedAt = 0; renderLaps();
    event(`${isDemo() ? 'Demo: ' : ''}Started a fresh swim session.`); toast('New session started.'); $('resetDialog').close();
  } catch (error) { fail(error); }
  finally { state.busy = false; $('confirmNewSession').disabled = false; render(); }
});

$('exportBtn').addEventListener('click', () => {
  $('exportLaps').disabled = !state.laps.length; $('exportMotion').disabled = !state.recorded.length;
  put('exportHint', `${number(state.laps.length)} lap entries · ${number(state.recorded.length)} recorded readings.`);
  $('exportDialog').showModal();
});
$('exportJson').addEventListener('click', () => { download(exportName('json'), JSON.stringify(snapshot(), null, 2), 'application/json'); $('exportDialog').close(); });
$('exportLaps').addEventListener('click', () => {
  download(exportName('csv'), csv([['source', 'length', 'wall_timestamp_ms', 'split_estimate_ms', 'wall_departure_ms'],
    ...splits(state.laps).map(l => [source(), l.index, l.wallMs, l.splitMs, l.turnMs])]), 'text/csv;charset=utf-8');
  $('exportDialog').close();
});
$('exportMotion').addEventListener('click', () => {
  download(exportName('csv'), csv([['browser_time', 'source', 'session_ms', 'distance_mm', 'stage', 'motor_command_percent', 'lengths', 'imu_valid', 'imu_samples', 'imu_errors', 'sample_age_ms', 'accel_x_g', 'accel_y_g', 'accel_z_g', 'gyro_x_dps', 'gyro_y_dps', 'gyro_z_dps', 'stroke_candidates', 'cycles_per_min', 'turn_candidates'],
    ...state.recorded.map(r => [r.time, r.source, r.sessionMs, r.distanceMm, r.stage, r.motor, r.laps, r.valid, r.samples, r.errors, r.ageMs, ...r.accel, ...r.gyro, r.strokes, r.rate, r.turns])]), 'text/csv;charset=utf-8');
  $('exportDialog').close();
});
$('speakBtn').addEventListener('click', () => {
  if (!state.status) return;
  if (!('speechSynthesis' in window)) { toast('Speech is unavailable in this browser.'); return; }
  const s = state.status, seconds = Math.floor(s.sessionMs / 1000), unit = state.pool.unit === 'm' ? 'metres' : 'yards';
  const text = `${simulated() ? 'Simulated swim. ' : ''}You have completed ${s.laps} lengths, ${number(distanceFor())} ${unit}, in ${Math.floor(seconds / 60)} minutes and ${seconds % 60} seconds. ${state.laps.length ? `Your estimated average pace is ${duration(paceFor())} per one hundred ${unit}.` : ''}`;
  speechSynthesis.cancel(); speechSynthesis.speak(new SpeechSynthesisUtterance(text));
});

$('poolLength').value = String(state.pool.length); $('poolUnit').value = state.pool.unit;
$('poolForm').addEventListener('submit', e => {
  e.preventDefault();
  const length = Number($('poolLength').value), unit = $('poolUnit').value;
  if (!Number.isFinite(length) || length < 1 || length > 200 || !['m', 'yd'].includes(unit)) { fail(new Error('Use a pool length between 1 and 200 metres or yards.')); return; }
  try { persist('pool', {length, unit}); state.pool = {length, unit}; render(); toast('Pool length saved in this browser.'); }
  catch { fail(new Error('This browser could not save your pool preference.')); }
});

// ---------- Dialogs, theme, misc ----------
for (const b of $$('[data-open-help]')) b.addEventListener('click', () => $('helpDialog').showModal());
for (const b of $$('[data-close]')) b.addEventListener('click', () => b.closest('dialog').close());
for (const d of $$('dialog')) d.addEventListener('click', e => {
  if (e.target !== d) return;
  const r = d.getBoundingClientRect();
  if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) d.close();
});
$('dismissError').addEventListener('click', () => { $('errorBanner').hidden = true; });
$('clearLogBtn').addEventListener('click', () => { log = []; $('eventLog').replaceChildren(); event('Activity view cleared.'); });

function applyTheme(choice) {
  if (choice === 'light' || choice === 'dark') document.documentElement.dataset.theme = choice; else delete document.documentElement.dataset.theme;
  for (const b of $$('[data-theme-choice]')) b.setAttribute('aria-pressed', String(b.dataset.themeChoice === choice));
}
let theme = load('theme', 'system');
applyTheme(['light', 'dark'].includes(theme) ? theme : 'system');
for (const b of $$('[data-theme-choice]')) b.addEventListener('click', () => {
  theme = b.dataset.themeChoice; applyTheme(theme);
  try { persist('theme', theme); } catch { /* the choice still applies to this visit */ }
});

// ---------- Demo: opt-in, never uses Bluetooth and never archives real sessions ----------
function tickDemo() {
  receiveStatus(decodeStatus(encodeStatus(sim.status())));
  receiveMotion(decodeMotion(encodeMotion(sim.motion())));
}
function startDemo() {
  if (state.connection === 'connected') return;
  sim = new SwimSimulator();
  Object.assign(state, {mode: 'demo', connection: 'disconnected', name: 'AquaTap · demo', firmware: '7.3.0 · demo', recording: false, recorded: [], cue: null});
  editor.save = {state: 'idle'};
  const now = Date.now(), elapsed = sim.elapsed();
  state.series = Array.from({length: 120}, (_, i) => {
    const m = sim.motionAt(elapsed - (119 - i) * 200);
    return {time: now - (119 - i) * 200, accel: m.accelMg.map(x => x / 1000), gyro: m.gyroMdps.map(x => x / 1000)};
  });
  receiveZones(sim.zones);
  state.laps = sim.laps(); state.syncedAt = Date.now();
  tickDemo(); renderLaps();
  clearInterval(demoTimer); demoTimer = setInterval(tickDemo, 200);
  event('Demo started. All readings and controls in this mode are simulated.'); render();
}
function stopDemo() {
  clearInterval(demoTimer); demoTimer = null; sim = null;
  Object.assign(state, {mode: 'offline', status: null, motion: null, laps: [], series: [], recording: false, recorded: [], updated: 0, motionUpdated: 0,
    name: 'No device connected', firmware: '—', zones: null, cue: null, syncedAt: 0});
  editor.save = {state: 'idle'}; loadDraft(DEFAULT_ZONES);
  put('rawStatus', '—'); put('rawMotion', '—'); put('rawZones', '—');
  renderLaps(); event('Demo ended. Ready for a real AquaTap connection.'); render();
}
$('demoBtn').addEventListener('click', startDemo);
$('exitDemo').addEventListener('click', stopDemo);

// ---------- Start ----------
const policy = document.permissionsPolicy || document.featurePolicy;
const compat = !window.isSecureContext ? 'Bluetooth needs HTTPS or localhost. Open the dashboard from the local launcher (http://127.0.0.1:8788) in a full browser tab.'
  : !bluetooth ? 'This browser doesn’t support Web Bluetooth. Use Chrome or Edge on a computer to connect AquaTap. You can still try the demo.'
  : policy?.allowsFeature && !policy.allowsFeature('bluetooth') ? 'Bluetooth is blocked in this embedded preview. Open the dashboard in its own Chrome or Edge tab.' : '';
if (compat) { put('compatText', compat); $('compatBanner').hidden = false; }
loadDraft(DEFAULT_ZONES);
renderSaved(); renderLaps();
showView(location.hash.slice(1));
if (params.get('demo') === '1') startDemo();
setInterval(() => { if (state.status || state.cue) render(); }, 1000);
