import {test} from 'node:test';
import assert from 'node:assert/strict';
import {UUID, command} from '../protocol.mjs';
import {AquaTapBLE} from '../bluetooth.mjs';
import {createMockBluetooth} from './mock-bluetooth.mjs';

const zones = {rangeMm: 3000, closeMm: 2000, turnMm: 1200, hysteresisMm: 150};
const bucket = {rangeMm: 600, closeMm: 400, turnMm: 200, hysteresisMm: 50};
const hex = a => Array.from(a, b => b.toString(16).padStart(2, '0')).join('');

test('GATT work is serialized and recovers after a failed operation', async () => {
  const client = new AquaTapBLE(); client.device = {gatt: {connected: true}};
  let running = 0, max = 0;
  const order = [];
  const task = (id, bad = false) => client.run(async () => { running++; max = Math.max(max, running); await new Promise(r => setTimeout(r, 5)); order.push(id); running--; if (bad) throw new Error('test failure'); return id; });
  const result = await Promise.allSettled([task(1), task(2, true), task(3)]);
  assert.equal(max, 1); assert.deepEqual(order, [1, 2, 3]); assert.equal(result[1].status, 'rejected'); assert.equal(result[2].value, 3);
});
test('queued stale work is rejected after disconnect', async () => {
  const client = new AquaTapBLE(); client.device = {gatt: {connected: true, disconnect() { this.connected = false; }}};
  const pending = client.run(() => 42); client.disconnect(); await assert.rejects(pending, /disconnected/);
});
test('full 200-entry lap log is fetched through three atomic pages', async () => {
  const client = new AquaTapBLE(); client.device = {gatt: {connected: true}};
  let first = 0;
  const pages = [];
  client.chars.control = {async writeValueWithResponse(a) { assert.equal(a[0], 3); first = new DataView(a.buffer).getUint16(1, true); pages.push(first); }};
  client.chars.laps = {async readValue() {
    const n = Math.min(80, 200 - first), a = new Uint8Array(6 + n * 6), v = new DataView(a.buffer); a[0] = 1; a[1] = n; v.setUint16(2, first, true); v.setUint16(4, 200, true);
    for (let i = 0; i < n; i++) { v.setUint32(6 + i * 6, (first + i + 1) * 36000, true); v.setUint16(10 + i * 6, 1500, true); }
    return new DataView(a.buffer);
  }};
  const laps = await client.readLaps(); assert.equal(laps.length, 200); assert.deepEqual(pages, [0, 80, 160]); assert.equal(laps.at(-1).index, 200);
});
test('connect uses name prefix and grants the custom service, then disconnects cleanly', async () => {
  let options, disconnect = false;
  const status = new EventTarget(); status.readValue = async () => new DataView(Uint8Array.of(1, 0, 19, 0, 255, 255, 0, 0, 0, 0, 0, 0).buffer); status.startNotifications = async () => {};
  const z = command(4, zones).subarray(1); const zone = {readValue: async () => new DataView(z.buffer, z.byteOffset, z.byteLength)};
  const motion = {readValue: async () => { const a = new Uint8Array(42); a[0] = 1; a[1] = 7; return new DataView(a.buffer); }};
  const device = new EventTarget(); device.name = 'AquaTap-v7.2.0';
  device.gatt = {connected: false, async connect() { this.connected = true; return {async getPrimaryService(id) { if (id !== UUID.service) throw new Error('DIS absent'); return {async getCharacteristic(uuid) { return {[UUID.status]: status, [UUID.zones]: zone, [UUID.motion]: motion, [UUID.laps]: {}, [UUID.control]: {}}[uuid]; }}; }}; }, disconnect() { this.connected = false; disconnect = true; }};
  const client = new AquaTapBLE({async requestDevice(o) { options = o; return device; }});
  let latest;
  client.addEventListener('connection', e => { latest = e.detail; }); await client.connect();
  assert.equal(options.filters[0].namePrefix, 'AquaTap'); assert.ok(options.optionalServices.includes(UUID.service)); assert.equal(client.connected, true); assert.equal(latest.firmware, 'Unknown');
  client.disconnect(); assert.equal(disconnect, true); assert.equal(client.connected, false);
});

function connectionFixture({linkErrors = [], statusError = null, serviceError = null, wait = async () => {}} = {}) {
  let attempts = 0;
  const device = new EventTarget(); device.name = 'AquaTap-v7.2.0';
  const status = new EventTarget();
  status.readValue = async () => { if (statusError) throw statusError; return new DataView(Uint8Array.of(1, 0, 19, 0, 255, 255, 0, 0, 0, 0, 0, 0).buffer); };
  status.startNotifications = async () => {};
  const z = command(4, zones).subarray(1);
  const service = {async getCharacteristic(uuid) {
    if (uuid === UUID.motion) throw new DOMException('Optional motion absent', 'NotFoundError');
    return {[UUID.status]: status, [UUID.zones]: {readValue: async () => new DataView(z.buffer, z.byteOffset, z.byteLength)}, [UUID.laps]: {}, [UUID.control]: {}}[uuid];
  }};
  device.gatt = {connected: false, async connect() {
    const error = linkErrors[attempts++];
    if (error) { device.dispatchEvent(new Event('gattserverdisconnected')); throw error; }
    this.connected = true;
    return {async getPrimaryService(uuid) { if (uuid !== UUID.service) throw new DOMException('DIS absent', 'NotFoundError'); if (serviceError) throw serviceError; return service; }};
  }, disconnect() { this.connected = false; device.dispatchEvent(new Event('gattserverdisconnected')); }};
  const client = new AquaTapBLE({requestDevice: async () => device}, {wait});
  return {client, device, attempts: () => attempts};
}

test('transient Windows link failure retries the selected device without concurrent reconnect', async () => {
  const f = connectionFixture({linkErrors: [new DOMException('Connection Error: Connection attempt failed.', 'NetworkError')]});
  const states = []; f.client.addEventListener('connection', e => states.push(e.detail.state));
  try { await f.client.connect(); assert.equal(f.attempts(), 2); assert.equal(f.client.connected, true); assert.equal(states.includes('reconnecting'), false); }
  finally { f.client.disconnect(); }
});
test('persistent Windows link failure stops after three attempts with useful pairing guidance', async () => {
  const error = new DOMException('Connection Error: Connection attempt failed.', 'NetworkError');
  const f = connectionFixture({linkErrors: [error, error, error]});
  await assert.rejects(f.client.connect(), e => e.connectionPhase === 'Bluetooth link' && e.originalMessage === error.message && /Windows Bluetooth settings/.test(e.help));
  assert.equal(f.attempts(), 3); assert.equal(f.client.connected, false); assert.equal(f.client.wantConnection, false); assert.equal(f.client.opening, false);
});
test('authentication rejection is not retried as a transient radio failure', async () => {
  const f = connectionFixture({linkErrors: [new DOMException('Authentication rejected.', 'NetworkError')]});
  await assert.rejects(f.client.connect(), /Authentication rejected/); assert.equal(f.attempts(), 1);
});
test('encrypted read failure is identified separately from the Bluetooth link', async () => {
  const f = connectionFixture({statusError: new DOMException('GATT Error: Not paired.', 'NetworkError')});
  await assert.rejects(f.client.connect(), e => e.connectionPhase === 'Encrypted swim data' && /pairing prompt/.test(e.help));
  assert.equal(f.attempts(), 1); assert.equal(f.device.gatt.connected, false);
});
test('missing AquaTap service reports discovery failure rather than generic connection failure', async () => {
  const f = connectionFixture({serviceError: new DOMException('No Services matching UUID.', 'NotFoundError')});
  await assert.rejects(f.client.connect(), e => e.connectionPhase === 'AquaTap service' && /7\.2\.0 or later/.test(e.help));
  assert.equal(f.attempts(), 1);
});
test('manual disconnect during retry cancels setup without opening another link', async () => {
  let client;
  const f = connectionFixture({linkErrors: [new DOMException('Connection Error: Connection attempt failed.', 'NetworkError')], wait: async () => client.disconnect()}); client = f.client;
  await assert.rejects(client.connect(), e => e.name === 'AbortError'); assert.equal(f.attempts(), 1); assert.equal(client.connected, false);
});

// ---- Against the simulated pod (tests/mock-bluetooth.mjs) ----
async function connected(options = {}) {
  const mock = createMockBluetooth({latencyMs: 1, connectMs: 1, ...options});
  const client = new AquaTapBLE(mock), seen = {zones: [], status: 0, connection: []};
  client.addEventListener('zones', e => seen.zones.push(e.detail));
  client.addEventListener('status', () => seen.status++);
  client.addEventListener('connection', e => seen.connection.push(e.detail));
  await client.connect();
  return {mock, client, seen};
}

test('a simulated pod connects with status, alert distances and firmware version', async () => {
  const {client, seen} = await connected();
  try {
    assert.equal(client.connected, true); assert.ok(seen.status >= 1);
    assert.deepEqual(seen.zones, [zones]);
    assert.deepEqual(seen.connection.at(-1), {state: 'connected', name: 'AquaTap-v7.3.0', firmware: '7.3.0+0', motion: true});
  } finally { client.disconnect(); }
});
test('distances the dashboard would not send still let the pod connect', async () => {
  const odd = {rangeMm: 250, closeMm: 150, turnMm: 80, hysteresisMm: 20};
  const {client, seen} = await connected({zones: odd});
  try { assert.equal(client.connected, true); assert.deepEqual(seen.zones, [odd]); } finally { client.disconnect(); }
});
test('saving alert distances writes them, then confirms them by reading the Zones characteristic', async () => {
  const {mock, client, seen} = await connected();
  try {
    const confirmed = await client.setZones(bucket);
    assert.deepEqual(confirmed, bucket); assert.deepEqual(mock.sim.zones, bucket); assert.deepEqual(seen.zones.at(-1), bucket);
    assert.equal(hex(mock.writes.at(-1)), '0458029001c8003200');
    assert.deepEqual(await client.readZones(), bucket);
  } finally { client.disconnect(); }
});
test('a refused save reports the distances the pod kept', async () => {
  const {client, seen} = await connected({failZones: 'reject'});
  try {
    await assert.rejects(client.setZones(bucket), e => e.code === 'rejected' && /kept its previous/.test(e.message) && JSON.stringify(e.readBack) === JSON.stringify(zones));
    assert.deepEqual(seen.zones.at(-1), zones);
  } finally { client.disconnect(); }
});
test('a save the pod applies but cannot store in flash is reported as not saved', async () => {
  const {client} = await connected({failZones: 'flash'});
  try { await assert.rejects(client.setZones(bucket), e => e.code === 'not-saved' && /revert when it restarts/.test(e.message) && e.readBack.rangeMm === 600); }
  finally { client.disconnect(); }
});
test('a read-back that differs from what was written is a mismatch', async () => {
  const {client} = await connected({failZones: 'mismatch'});
  try { await assert.rejects(client.setZones(bucket), e => e.code === 'mismatch' && e.readBack.hysteresisMm === 40); }
  finally { client.disconnect(); }
});
test('a save that cannot be read back is unconfirmed, not reported as saved', async () => {
  const {client} = await connected();
  try {
    client.chars.zones.readValue = async () => { throw new DOMException('GATT operation failed for unknown reason.', 'NotSupportedError'); };
    await assert.rejects(client.setZones(bucket), e => e.code === 'unconfirmed' && e.readBack === null && /could not be read back/.test(e.message));
  } finally { client.disconnect(); }
});
test('invalid distances are refused before anything is written', async () => {
  const {mock, client} = await connected();
  try {
    const before = mock.writes.length;
    await assert.rejects(client.setZones({...bucket, turnMm: 450}), /closer to the wall/);
    assert.equal(mock.writes.length, before); assert.deepEqual(mock.sim.zones, zones);
  } finally { client.disconnect(); }
});
test('cue previews and a new session are single control writes', async () => {
  const {mock, client} = await connected();
  try {
    await client.testCue(3); assert.equal(mock.sim.cue.stage, 3);
    await client.stopCue(); assert.equal(mock.sim.cue.stage, 0, 'a clear-water preview replaces the playing cue');
    await client.newSession(); assert.equal(mock.sim.status().laps, 0);
    assert.deepEqual(mock.writes.slice(-3).map(hex), ['0203', '0200', '01']);
  } finally { client.disconnect(); }
});
test('the simulated lap log syncs through the paged protocol', async () => {
  const {mock, client} = await connected({offsetMs: 90 * 36000});
  try {
    const laps = await client.readLaps();
    assert.equal(laps.length, 90); assert.equal(laps[0].index, 1); assert.equal(laps.at(-1).index, 90);
    assert.deepEqual(mock.writes.filter(w => w[0] === 3).map(hex), ['030000', '035000']);
  } finally { client.disconnect(); }
});
