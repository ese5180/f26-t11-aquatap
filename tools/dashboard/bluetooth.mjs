// Web Bluetooth client for the AquaTap swim service. Emits:
//   connection {state: choosing|connecting|connected|reconnecting|disconnected, name?, firmware?, motion?}
//   status / motion / zones (decoded packets), progress / notice (text), error (Error)
import {UUID, ZONE_FIELDS, decodeStatus, decodeMotion, decodeZones, decodeLaps, command} from './protocol.mjs';

export class AquaTapBLE extends EventTarget {
  constructor(bluetooth = globalThis.navigator?.bluetooth, {wait = ms => new Promise(resolve => setTimeout(resolve, ms))} = {}) {
    super(); this.bluetooth = bluetooth; this.device = null; this.chars = {}; this.chain = Promise.resolve();
    this.connected = false; this.connecting = false; this.wantConnection = false; this.lastStatus = 0;
    this.generation = 0; this.timer = null; this.retryTimer = null; this.retries = 0; this.motionErrors = 0;
    this.wait = wait; this.opening = false;
    this.statusListener = e => this.receiveStatus(e.target.value);
    this.disconnectListener = () => this.lostConnection();
  }

  emit(type, detail) { this.dispatchEvent(new CustomEvent(type, {detail})); }

  async step(phase, operation) {
    this.emit('progress', phase);
    try { return await operation(); }
    catch (cause) {
      const error = new Error(`${phase}: ${cause.message || cause}`, {cause});
      error.name = cause.name || 'Error'; error.connectionPhase = phase;
      error.originalMessage = cause.message || String(cause);
      if (phase === 'Bluetooth link') error.help = 'Windows could not open the Bluetooth link. Close other AquaTap tabs and phone Bluetooth apps. If it still fails, remove the old AquaTap entry in Windows Bluetooth settings, restart the board, pair it again using Add device > Bluetooth, then reconnect here. Restarting clears the board’s unsaved lap log.';
      else if (phase === 'Encrypted swim data') error.help = 'The Bluetooth link opened, but encrypted swim data could not be read. Accept the Windows pairing prompt. If pairing fails, remove the old AquaTap pairing in Windows Bluetooth settings and pair it again. Then reconnect here.';
      else if (phase === 'AquaTap service') error.help = 'The Bluetooth link opened, but the AquaTap swim service was unavailable. Select the board running AquaTap 7.2.0 or later. If this device was paired before a firmware update, remove its old Windows pairing and pair again.';
      throw error;
    }
  }

  // Chromium rejects concurrent GATT operations. Keep multi-step writes/reads atomic too.
  run(operation) {
    const token = this.generation;
    const task = this.chain.catch(() => {}).then(() => {
      if (token !== this.generation || !this.device?.gatt?.connected) throw new Error('AquaTap is disconnected.');
      return operation();
    });
    this.chain = task.catch(() => {}); return task;
  }

  async connect() {
    if (this.connecting || this.connected) return;
    if (!this.bluetooth) throw new Error('Open this dashboard in Chrome or Edge on your computer to use Bluetooth.');
    this.connecting = true; this.emit('connection', {state: 'choosing'});
    try {
      // Keep this call directly in the click handler path: it requires user activation.
      const device = await this.bluetooth.requestDevice({filters: [{namePrefix: 'AquaTap'}], optionalServices: [UUID.service, 'device_information']});
      if (this.device) this.device.removeEventListener('gattserverdisconnected', this.disconnectListener);
      this.device = device; this.device.addEventListener('gattserverdisconnected', this.disconnectListener);
      this.wantConnection = true; this.retries = 0;
      await this.open();
    } catch (error) {
      this.wantConnection = false; this.connected = false;
      clearTimeout(this.timer); clearTimeout(this.retryTimer);
      this.generation++; this.chars = {};
      if (this.device?.gatt?.connected) this.device.gatt.disconnect();
      this.emit('connection', {state: 'disconnected'}); throw error;
    } finally { this.connecting = false; }
  }

  async open() {
    if (this.opening) throw new Error('An AquaTap connection is already in progress.');
    this.opening = true;
    try {
      this.generation++; this.chars = {}; this.chain = Promise.resolve();
      const token = this.generation;
      const check = () => { if (token !== this.generation || !this.wantConnection) throw new DOMException('The AquaTap connection was cancelled.', 'AbortError'); };
      this.emit('connection', {state: 'connecting', name: this.device.name});
      let server;
      await this.step('Bluetooth link', async () => {
        for (let attempt = 0; attempt < 3; attempt++) {
          check();
          try { server = await this.device.gatt.connect(); check(); return; }
          catch (error) {
            check();
            const transient = error.name === 'NetworkError' && /connection attempt failed|unknown error when connecting|connection failed for unknown reason|no longer in range/i.test(error.message);
            if (!transient || attempt === 2) throw error;
            this.emit('progress', `Bluetooth link failed; retrying (${attempt + 2}/3).`);
            await this.wait(800 * (attempt + 1));
          }
        }
      });
      check();
      const service = await this.step('AquaTap service', () => server.getPrimaryService(UUID.service));
      for (const key of ['status', 'laps', 'control', 'zones']) { check(); this.chars[key] = await this.step(`Discover ${key}`, () => service.getCharacteristic(UUID[key])); }
      try { this.chars.motion = await service.getCharacteristic(UUID.motion); }
      catch (e) { if (e.name !== 'NotFoundError') throw e; this.emit('notice', 'This firmware has no motion characteristic. Update to AquaTap 7.2.0 or later for six-axis data.'); }
      check();
      this.receiveStatus(await this.step('Encrypted swim data', () => this.chars.status.readValue()));
      check();
      this.emit('zones', decodeZones(await this.step('Wall alert settings', () => this.chars.zones.readValue())));
      this.chars.status.addEventListener('characteristicvaluechanged', this.statusListener);
      try { await this.chars.status.startNotifications(); }
      catch { this.emit('notice', 'Status notifications are unavailable; using periodic reads.'); }
      let firmware = 'Unknown';
      try {
        const dis = await server.getPrimaryService('device_information');
        const revision = await dis.getCharacteristic('firmware_revision_string');
        firmware = new TextDecoder().decode(await revision.readValue()).replaceAll('\0', '');
      } catch { /* Device Information is optional. Never substitute a fabricated version. */ }
      check();
      if (!this.device.gatt.connected) throw new DOMException('Bluetooth disconnected before setup finished.', 'NetworkError');
      this.connected = true; this.retries = 0; this.motionErrors = 0;
      this.emit('connection', {state: 'connected', name: this.device.name || 'AquaTap', firmware, motion: !!this.chars.motion});
      this.poll();
    } finally { this.opening = false; }
  }

  receiveStatus(value) {
    try { const s = decodeStatus(value); this.lastStatus = Date.now(); this.emit('status', s); }
    catch (e) { this.emit('error', e); }
  }

  async poll() {
    const token = this.generation;
    if (!this.connected) return;
    try {
      if (this.chars.motion) {
        const m = await this.run(() => this.chars.motion.readValue());
        if (token !== this.generation) return;
        this.emit('motion', decodeMotion(m)); this.motionErrors = 0;
      }
      if (Date.now() - this.lastStatus > 1500) this.receiveStatus(await this.run(() => this.chars.status.readValue()));
    } catch (error) {
      if (token !== this.generation) return;
      if (!this.device?.gatt?.connected) { this.lostConnection(); return; }
      if (++this.motionErrors === 1 || this.motionErrors % 25 === 0) this.emit('error', error);
    }
    if (token === this.generation && this.connected) this.timer = setTimeout(() => this.poll(), 200);
  }

  lostConnection() {
    // Setup owns initial errors/retries. Do not launch another open() from a
    // disconnect event while discovery or Windows pairing is still running.
    if (this.opening) return;
    clearTimeout(this.timer); clearTimeout(this.retryTimer);
    this.chars.status?.removeEventListener('characteristicvaluechanged', this.statusListener);
    this.connected = false; this.generation++; this.chars = {}; this.chain = Promise.resolve();
    this.emit('connection', {state: this.wantConnection ? 'reconnecting' : 'disconnected'});
    if (this.wantConnection && this.retries < 4) {
      const delay = Math.min(8000, 1000 * 2 ** this.retries++);
      this.retryTimer = setTimeout(async () => {
        if (!this.wantConnection) return;
        try { await this.open(); } catch (e) { this.emit('error', e); this.lostConnection(); }
      }, delay);
    } else if (this.wantConnection) {
      this.wantConnection = false; this.emit('connection', {state: 'disconnected'});
      this.emit('notice', 'Connection lost. Bring AquaTap nearby, disconnect other Bluetooth apps, then connect again.');
    }
  }

  disconnect() {
    this.wantConnection = false; clearTimeout(this.timer); clearTimeout(this.retryTimer);
    this.chars.status?.removeEventListener('characteristicvaluechanged', this.statusListener);
    this.generation++; this.connected = false; this.chars = {};
    if (this.device?.gatt?.connected) this.device.gatt.disconnect();
    this.emit('connection', {state: 'disconnected'});
  }

  async write(payload) {
    return this.run(async () => {
      if (!this.chars.control) throw new Error('AquaTap controls are unavailable.');
      await this.chars.control.writeValueWithResponse(payload);
    });
  }

  async newSession() { await this.write(command(1)); }
  async testCue(stage) { await this.write(command(2, stage)); }
  // A clear-water preview replaces a playing cue: silence until the 3 s preview ends.
  async stopCue() { await this.write(command(2, 0)); }

  async readZones() {
    const zones = await this.run(async () => decodeZones(await this.chars.zones.readValue()));
    this.emit('zones', zones); return zones;
  }

  // Writes the alert distances (stored in flash), then reads the Zones
  // characteristic back. Resolves with the read-back only when it matches what
  // was written. Otherwise rejects with error.code:
  //   rejected    the pod refused them and kept its previous distances
  //   not-saved   applied, but the pod reported an error storing them in flash
  //   mismatch    the write succeeded but the pod reports other distances
  //   unconfirmed the distances could not be read back
  // and error.readBack (the pod's distances, or null when unknown).
  async setZones(z) {
    const payload = command(4, z); // validates before touching the radio
    const {writeError, readBack, readError} = await this.run(async () => {
      let writeError = null, readBack = null, readError = null;
      try { await this.chars.control.writeValueWithResponse(payload); } catch (e) { writeError = e; }
      try { readBack = decodeZones(await this.chars.zones.readValue()); } catch (e) { readError = e; }
      return {writeError, readBack, readError};
    });
    if (readBack) this.emit('zones', readBack);
    const same = !!readBack && ZONE_FIELDS.every(k => readBack[k] === z[k]);
    if (!writeError && same) return readBack;
    if (writeError && !readBack && !this.device?.gatt?.connected) throw writeError;
    const code = !readBack ? 'unconfirmed' : writeError ? (same ? 'not-saved' : 'rejected') : 'mismatch';
    const message = {
      rejected: 'AquaTap rejected these alert distances and kept its previous ones.',
      'not-saved': 'AquaTap is using the new alert distances but could not store them in flash. They will revert when it restarts.',
      mismatch: 'AquaTap reports different alert distances from the ones sent. Check them and save again.',
      unconfirmed: writeError ? 'The alert distances could not be written or read back. Check the connection, then re-read them.' : 'The alert distances were sent, but they could not be read back to confirm. Re-read them before swimming.',
    }[code];
    const error = new Error(message, {cause: writeError || readError || undefined});
    error.code = code; error.readBack = readBack; throw error;
  }

  async readLaps() {
    return this.run(async () => {
      let first = 0, total = null;
      const result = [];
      for (let page = 0; page < 3; page++) {
        await this.chars.control.writeValueWithResponse(command(3, first));
        const data = decodeLaps(await this.chars.laps.readValue(), first);
        if (total !== null && data.logged < total) throw new Error('The swim session changed while syncing. Try again.');
        total = data.logged; result.push(...data.laps); first += data.laps.length;
        if (first >= total) return result;
        if (!data.laps.length) throw new Error('The lap log returned an empty page. Try syncing again.');
      }
      return result;
    });
  }
}
