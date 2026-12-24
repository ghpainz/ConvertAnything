// iOS seçici tekerleği: silindir üstünde döner, fırlatılır, en yakın değere yayla oturur.
import { Spring, clamp } from './motion.js';

const SLOTS = 7, STEP = 34;     // görünen satır sayısı, satırlar arası açı (derece)

export class Wheel {
  constructor(el, { onpick = () => { }, onopen = () => { } } = {}) {
    this.el = el; this.items = []; this.s = new Spring(0, .42, .74); this.onpick = onpick; this.locked = false;
    this.drum = document.createElement('div'); this.drum.className = 'drum'; el.append(this.drum);
    this.slots = Array.from({ length: SLOTS }, () => { const b = document.createElement('b'); this.drum.append(b); return b; });
    let y0 = 0, from = 0, moved = 0, trail = [], acc = 0;
    el.addEventListener('pointerdown', e => {
      if (this.locked || this.items.length < 2 || e.button) return;
      el.setPointerCapture(e.pointerId);
      this.held = true; y0 = e.clientY; from = this.s.x; moved = 0; trail = [[e.timeStamp, y0]]; this.touched?.();
    });
    el.addEventListener('pointermove', e => {
      if (!this.held) return;
      const dy = e.clientY - y0; moved = Math.max(moved, Math.abs(dy));
      this.s.snap(from - dy / this.pitch());
      trail.push([e.timeStamp, e.clientY]); if (trail.length > 6) trail.shift();
    });
    const up = e => {
      if (!this.held) return;
      this.held = false;
      if (moved < 5) {
        const r = el.getBoundingClientRect(), k = (e.clientY - r.top) / r.height;
        if (k > .3 && k < .7) { this.s.to = Math.round(this.s.x); onopen(); } else this.go(Math.round(this.s.x) + (k < .5 ? -1 : 1), true);
        return;
      }
      const [t, y] = trail[0], v = -(e.clientY - y) / Math.max(8, e.timeStamp - t) * 1000 / this.pitch();
      this.s.tune(.62, .82); this.s.v = clamp(v, -60, 60);
      this.go(Math.round(this.s.x + this.s.v * .22), true, true);
    };
    el.addEventListener('pointerup', up); el.addEventListener('pointercancel', up);
    el.addEventListener('wheel', e => {
      if (this.locked || this.items.length < 2) return;
      e.preventDefault(); this.touched?.(); acc += e.deltaY;
      if (Math.abs(acc) >= 40) { this.go(this.s.to + Math.sign(acc), true); acc = 0; }
    }, { passive: false });
    el.addEventListener('keydown', e => {
      const d = { ArrowDown: 1, ArrowUp: -1, PageDown: 5, PageUp: -5 }[e.key];
      if (d && !this.locked) { e.preventDefault(); this.touched?.(); this.go(this.s.to + d, true); }
      if ((e.key === 'Enter' || e.key === ' ') && !this.locked) { e.preventDefault(); onopen(); }
    });
  }
  pitch() { return this.el.getBoundingClientRect().height * .30; }
  get value() { return this.at(Math.round(this.s.to)); }
  at(i) { const n = this.items.length; return n ? this.items[((i % n) + n) % n] : ''; }
  // Liste değişince görünen değer yerinde kalır, tekerlek yeni değere döner
  set(items, value) {
    if (items.join() !== this.items.join()) {
      const old = this.at(Math.round(this.s.x));
      this.items = items;
      const i = Math.max(0, items.indexOf(old));
      this.s.snap(i);
      if (old && !items.includes(old)) this.s.x = i - 2.4;      // yeni türe geçiş: içeri yuvarlan
    }
    this.show(value);
  }
  show(value, spin = 0) {
    const n = this.items.length, i = this.items.indexOf(value);
    if (i < 0) return;
    let d = (((i - this.s.to) % n) + n) % n; if (d > n / 2) d -= n;
    if (!Number.isInteger(d)) d = i - this.s.to;
    this.s.tune(spin ? .95 : .55, spin ? .86 : .78); this.s.to += d + spin * n; this.aria();
  }
  go(i, user, fling) {
    if (!fling) this.s.tune(.4, .72);
    if (this.items.length < 3) i = clamp(i, 0, this.items.length - 1);
    this.s.to = i; this.aria(); if (user) this.onpick(this.value);
  }
  aria() { this.el.setAttribute('aria-valuetext', this.value.toUpperCase()); this.el.setAttribute('aria-valuenow', this.items.indexOf(this.value)); this.el.setAttribute('aria-valuemax', this.items.length - 1); }
  step(dt) {
    if (!this.held) this.s.step(dt);
    const x = this.s.x, base = Math.round(x), n = this.items.length, half = SLOTS >> 1;
    if (x === this.px && this.items === this.pi) return;
    this.px = x; this.pi = this.items;
    for (let k = 0; k < SLOTS; k++) {
      // Her satır kendi yuvasında kalır; metin yalnızca arkadayken değişir
      const i = base - half + ((((k - base) % SLOTS) + SLOTS) % SLOTS), b = this.slots[k], a = (i - x) * STEP;
      const hide = Math.abs(a) > 88 || n < 3 && (i < 0 || i >= n);
      b.style.visibility = hide ? 'hidden' : '';
      if (hide) continue;
      const t = this.at(i).toUpperCase();
      if (b.t !== t) { b.t = b.textContent = t; b.style.setProperty('--fit', Math.min(1, 3.7 / Math.max(1, t.length)).toFixed(3)); }
      b.style.transform = `rotateX(${(-a).toFixed(2)}deg) translateZ(var(--rad))`;
      b.style.opacity = Math.max(0, Math.cos(a * Math.PI / 180) ** 2.6 - (Math.abs(a) > 20 ? .12 : 0)).toFixed(3);
    }
    const v = Math.abs(this.s.v);
    this.drum.style.filter = v > 6 ? `blur(${Math.min(2.4, v * .07).toFixed(1)}px)` : '';
  }
}
