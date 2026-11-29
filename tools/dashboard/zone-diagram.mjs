// Zone diagram: distance to the wall from the far end (left) to the wall
// (right), coloured by the cue the pod plays there, with the hysteresis band
// behind each threshold and an optional live-reading marker. In editor mode
// the three thresholds are draggable sliders (pointer and keyboard).
import {ZONE_NAMES} from './protocol.mjs';
import {CUES, THRESHOLDS, positionOf, distanceAt, scaleTicks, dragValue, handleRange, metresText} from './zones.mjs';

const BAND_KEYS = ['clear', 'range', 'close', 'turn'];
const pct = fraction => `${(fraction * 100).toFixed(3)}%`;
const metreLabel = mm => `${+(mm / 1000).toFixed(2)} m`;

function el(tag, className, attrs = {}) {
  const e = document.createElement(tag);
  if (className) e.className = className;
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  return e;
}

export class ZoneDiagram {
  constructor(root, {interactive = false, onInput = null, onCommit = null} = {}) {
    Object.assign(this, {root, interactive, onInput, onCommit, zones: null, end: 4000, step: 10, disabled: false, dragging: null});
    root.classList.add('zd');
    root.classList.toggle('zd-editor', interactive);
    this.track = el('div', 'zd-track');
    this.bands = {};
    for (const key of BAND_KEYS) {
      const band = el('div', `zd-band zd-${key}`), label = el('span', 'zd-band-label');
      label.textContent = CUES.find(c => c.key === key).short;
      band.append(label); this.bands[key] = band;
    }
    this.hyst = Object.fromEntries(THRESHOLDS.map(f => [f, el('div', 'zd-hyst')]));
    this.wall = el('div', 'zd-wall');
    this.wall.append(Object.assign(el('span', 'zd-wall-label'), {textContent: 'Wall'}));
    this.live = el('div', 'zd-live');
    this.liveLabel = el('span', 'zd-live-label');
    this.live.append(this.liveLabel);
    this.handles = {};
    for (const field of THRESHOLDS) {
      const attrs = interactive
        ? {role: 'slider', tabindex: '0', 'aria-label': `${ZONE_NAMES[field]} starts at`, 'aria-orientation': 'horizontal'}
        : {'aria-hidden': 'true'};
      const handle = el('div', `zd-handle zd-handle-${field}`, attrs);
      handle.dataset.field = field;
      handle.append(el('span', 'zd-grip'), el('span', 'zd-bubble'));
      this.handles[field] = handle;
    }
    this.fill = el('div', 'zd-fill');
    this.fill.append(...Object.values(this.bands), ...Object.values(this.hyst));
    this.track.append(this.fill, this.wall, this.live, ...Object.values(this.handles));
    this.axis = el('div', 'zd-axis', {'aria-hidden': 'true'});
    root.replaceChildren(this.track, this.axis);
    if (!interactive) this.track.setAttribute('aria-hidden', 'true');
    if (interactive) this.bind();
  }

  update({zones, end, step = this.step, liveMm = null, liveStage = null, invalid = false, muted = false, disabled = false}) {
    Object.assign(this, {zones, end, step, disabled});
    const at = mm => positionOf(mm, end), valid = v => Number.isInteger(v);
    const {rangeMm, closeMm, turnMm, hysteresisMm} = zones;
    this.root.classList.toggle('zd-invalid', invalid);
    this.root.classList.toggle('zd-muted', muted);
    this.root.classList.toggle('zd-disabled', disabled);

    // Band edges, kept in order so a half-typed value never draws negative widths.
    const b0 = valid(rangeMm) ? at(rangeMm) : 0;
    const b1 = Math.max(b0, valid(closeMm) ? at(closeMm) : b0);
    const b2 = Math.max(b1, valid(turnMm) ? at(turnMm) : b1);
    const edges = {clear: [0, b0], range: [b0, b1], close: [b1, b2], turn: [b2, 1]};
    for (const key of BAND_KEYS) {
      const [from, to] = edges[key], band = this.bands[key];
      band.style.left = pct(from); band.style.width = pct(Math.max(0, to - from));
      band.classList.toggle('zd-narrow', to - from < 0.1);
    }

    for (const field of THRESHOLDS) {
      const value = zones[field], hyst = this.hyst[field], handle = this.handles[field];
      const show = valid(value) && value <= end;
      handle.hidden = !show;
      if (show) {
        handle.style.left = pct(at(value));
        handle.querySelector('.zd-bubble').textContent = `${metresText(value)} m`;
        if (this.interactive) {
          const {min, max} = handleRange(field, zones, step);
          handle.setAttribute('aria-valuemin', String(Math.min(min, value)));
          handle.setAttribute('aria-valuemax', String(Math.max(max, value)));
          handle.setAttribute('aria-valuenow', String(value));
          handle.setAttribute('aria-valuetext', `${metresText(value)} metres from the wall`);
          handle.setAttribute('aria-disabled', String(disabled));
          handle.tabIndex = disabled ? -1 : 0;
        }
      }
      const h = valid(hysteresisMm) ? hysteresisMm : 0;
      hyst.hidden = !show || h <= 0;
      if (show && h > 0) { const from = at(value + h); hyst.style.left = pct(from); hyst.style.width = pct(at(value) - from); }
    }
    // Lift the middle value label below the track when neighbours crowd it.
    const crowded = (a, b) => valid(a) && valid(b) && Math.abs(at(a) - at(b)) < 0.13;
    const low = crowded(rangeMm, closeMm) || crowded(closeMm, turnMm);
    this.handles.closeMm.classList.toggle('zd-low', low);
    this.root.classList.toggle('zd-has-low', low);

    const hasLive = liveMm != null && Number.isFinite(liveMm);
    this.live.hidden = !hasLive;
    if (hasLive) {
      this.live.style.left = pct(at(liveMm));
      this.live.className = `zd-live zd-live-${CUES[liveStage ?? 0]?.key ?? 'clear'}${liveMm > end ? ' zd-beyond' : ''}`;
      this.liveLabel.textContent = `${liveMm > end ? '‹ ' : ''}${(liveMm / 1000).toFixed(2)} m`;
    }

    const ticks = scaleTicks(end);
    this.axis.replaceChildren(...ticks.map((mm, i) => {
      const tick = el('span', `zd-tick${i % 2 ? ' zd-tick-odd' : ''}`);
      tick.style.left = pct(at(mm)); tick.textContent = mm === 0 ? 'Wall' : metreLabel(mm);
      return tick;
    }));
  }

  emit(field, value) {
    if (Number.isFinite(value) && value !== this.zones[field]) this.onInput?.(field, value);
  }

  bind() {
    for (const [field, handle] of Object.entries(this.handles)) {
      handle.addEventListener('pointerdown', down => {
        if (this.disabled || down.button !== 0 || !Number.isInteger(this.zones?.[field])) return;
        down.preventDefault(); handle.focus();
        handle.setPointerCapture?.(down.pointerId);
        this.dragging = field; this.root.classList.add('zd-dragging');
        const move = e => {
          const r = this.track.getBoundingClientRect();
          this.emit(field, dragValue(field, distanceAt((e.clientX - r.left) / r.width, this.end), this.zones, this.step));
        };
        const up = e => {
          handle.releasePointerCapture?.(e.pointerId);
          for (const [type, fn] of [['pointermove', move], ['pointerup', up], ['pointercancel', up]]) handle.removeEventListener(type, fn);
          this.dragging = null; this.root.classList.remove('zd-dragging');
          this.onCommit?.(field);
        };
        handle.addEventListener('pointermove', move);
        handle.addEventListener('pointerup', up);
        handle.addEventListener('pointercancel', up);
      });
      handle.addEventListener('keydown', e => {
        const value = this.zones?.[field];
        if (this.disabled || !Number.isInteger(value)) return;
        const big = this.step * 10, range = () => handleRange(field, this.zones, this.step);
        // The wall is on the right: left/up move away from it (a larger distance).
        const next = {
          ArrowLeft: value + (e.shiftKey ? big : this.step), ArrowUp: value + (e.shiftKey ? big : this.step),
          ArrowRight: value - (e.shiftKey ? big : this.step), ArrowDown: value - (e.shiftKey ? big : this.step),
          PageUp: value + big, PageDown: value - big,
        }[e.key] ?? (e.key === 'Home' ? range().min : e.key === 'End' ? range().max : null);
        if (next == null) return;
        e.preventDefault();
        this.emit(field, dragValue(field, next, this.zones, this.step));
        this.onCommit?.(field);
      });
    }
  }
}
