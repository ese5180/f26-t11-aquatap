// Developer mock of navigator.bluetooth with one simulated AquaTap. It serves
// the swim service like src/swim_gatt.c (wire format 1, the same control
// parser rules and zone checks) so the Bluetooth client can be exercised in
// tests and in the browser without hardware: open index.html?mock, or
// ?mock=reject | flash | mismatch to make zone saves fail the way a pod can.
// Pairing and encryption are not modelled.
import {UUID, firmwareAcceptsZones} from '../protocol.mjs';
import {SwimSimulator, encodeStatus, encodeMotion, encodeZones, encodeLapPage} from '../simulator.mjs';

const dataView = a => new DataView(a.buffer, a.byteOffset, a.byteLength);
const bytesOf = data => ArrayBuffer.isView(data) ? new Uint8Array(data.buffer, data.byteOffset, data.byteLength).slice() : new Uint8Array(data).slice();
const attError = (name, message) => new DOMException(`${message} (mock)`, name);

export function createMockBluetooth({name = 'AquaTap-v7.3.0', firmware = '7.3.0+0', failZones = null, latencyMs = 25,
  connectMs = 350, now, zones, offsetMs} = {}) {
  const sim = new SwimSimulator({now, zones, offsetMs});
  const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
  const device = new EventTarget();
  let granted = [], pageFirst = 0, timer = null, lastNotify = 0, lastKey = '';
  const log = [];

  const online = () => { if (!device.gatt.connected) throw attError('NetworkError', 'GATT Server is disconnected. Cannot perform GATT operations.'); };
  class Characteristic extends EventTarget {
    constructor(uuid, {read, write} = {}) { super(); this.uuid = uuid; this.value = null; this.reader = read; this.writer = write; this.notifying = false; }
    async readValue() { await delay(latencyMs); online(); this.value = dataView(this.reader()); return this.value; }
    async writeValueWithResponse(data) { await delay(latencyMs); online(); const b = bytesOf(data); log.push(b); this.writer(b); }
    async startNotifications() { online(); this.notifying = true; return this; }
    notify(bytes) { if (this.notifying) { this.value = dataView(bytes); this.dispatchEvent(new Event('characteristicvaluechanged')); } }
  }

  function control(b) {
    const op = b[0];
    if (!b.length) throw attError('InvalidModificationError', 'GATT Error: invalid attribute length.');
    if (op === 1 && b.length === 1) { sim.newSession(); return; }
    if (op === 2 && b.length === 2) { if (b[1] > 4) throw attError('NotSupportedError', 'GATT Error: value not allowed.'); sim.testCue(b[1]); return; }
    if (op === 3 && b.length === 3) { pageFirst = b[1] | (b[2] << 8); return; }
    if (op === 4 && b.length === 9) {
      const v = new DataView(b.buffer, b.byteOffset, b.byteLength);
      const z = {rangeMm: v.getUint16(1, true), closeMm: v.getUint16(3, true), turnMm: v.getUint16(5, true), hysteresisMm: v.getUint16(7, true)};
      if (!firmwareAcceptsZones(z) || failZones === 'reject') throw attError('NotSupportedError', 'GATT Error: value not allowed.');
      if (failZones === 'mismatch') { sim.setZones({...z, hysteresisMm: Math.max(0, z.hysteresisMm - 10)}); return; }
      sim.setZones(z);
      if (failZones === 'flash') throw attError('NotSupportedError', 'GATT operation failed for unknown reason.');
      return;
    }
    if ([1, 2, 3, 4].includes(op)) throw attError('InvalidModificationError', 'GATT Error: invalid attribute length.');
    throw attError('NotSupportedError', 'GATT Error: value not allowed.');
  }

  const status = new Characteristic(UUID.status, {read: () => encodeStatus(sim.status())});
  const chars = {
    [UUID.status]: status,
    [UUID.laps]: new Characteristic(UUID.laps, {read: () => {
      const laps = sim.laps();
      return encodeLapPage(pageFirst, laps.length, laps.slice(pageFirst, pageFirst + 80));
    }}),
    [UUID.control]: new Characteristic(UUID.control, {write: control}),
    [UUID.zones]: new Characteristic(UUID.zones, {read: () => encodeZones(sim.zones)}),
    [UUID.motion]: new Characteristic(UUID.motion, {read: () => encodeMotion(sim.motion())}),
  };
  const revision = new Characteristic('firmware_revision_string', {read: () => new TextEncoder().encode(firmware)});
  const service = (uuid, table) => ({uuid, async getCharacteristic(id) {
    await delay(latencyMs); online();
    if (!table[id]) throw attError('NotFoundError', `No Characteristics matching UUID ${id} found in Service.`);
    return table[id];
  }});
  const services = {[UUID.service]: service(UUID.service, chars), device_information: service('device_information', {firmware_revision_string: revision})};
  const server = {device, get connected() { return device.gatt.connected; }, async getPrimaryService(uuid) {
    await delay(latencyMs); online();
    if (!granted.includes(uuid)) throw attError('SecurityError', 'Origin is not allowed to access the service.');
    return services[uuid];
  }};

  // Like swim_gatt.c: notify on a stage or lap change, and at least every second.
  function tick() {
    const s = sim.status(), key = `${s.stage}/${s.laps}`;
    if (key !== lastKey || Date.now() - lastNotify >= 1000) { lastKey = key; lastNotify = Date.now(); status.notify(encodeStatus(s)); }
  }
  function drop() {
    if (!device.gatt.connected) return;
    device.gatt.connected = false; clearInterval(timer); timer = null; status.notifying = false;
    device.dispatchEvent(new Event('gattserverdisconnected'));
  }
  device.id = 'mock-aquatap'; device.name = name;
  device.gatt = {device, connected: false,
    async connect() { await delay(connectMs); this.connected = true; clearInterval(timer); timer = setInterval(tick, 100); timer.unref?.(); return server; },
    disconnect: drop};

  return {
    sim, device, writes: log,
    simulateDrop: drop,
    async requestDevice(options) {
      await delay(latencyMs);
      if (!options?.filters?.some(f => name.startsWith(f.namePrefix ?? f.name ?? '\u0000'))) throw attError('NotFoundError', 'User cancelled the requestDevice() chooser.');
      granted = [...(options.optionalServices ?? [])];
      return device;
    },
  };
}
