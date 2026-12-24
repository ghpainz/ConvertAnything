import { Spring, motion, anim, smooth, quick, bounce, clamp, mix } from './motion.js';
import { createStage, TONES, MAX, DROPS } from './stage.js';
import { Wheel } from './wheel.js';
import { t as tx, say, group, lang, setLang, applyStatic } from './i18n.js';

const $ = q => document.querySelector(q), body = document.body, root = document.documentElement;
const I = {
  video: '<rect x="3" y="6" width="12.500" height="12" rx="3.500"/><path d="m15.500 10.500 5.500-3v9l-5.500-3"/>', audio: '<path d="M9 17.500V6l10-2v11.500"/><circle cx="6.500" cy="17.500" r="2.500"/><circle cx="16.500" cy="15.500" r="2.500"/>',
  image: '<rect x="3.500" y="4.500" width="17" height="15" rx="4"/><circle cx="9" cy="9.800" r="1.500"/><path d="m4 17 4.500-4 3 2.500 3.500-3.500 5 4.500"/>', document: '<path d="M13.500 3.500H8A2.500 2.500 0 0 0 5.500 6v12A2.500 2.500 0 0 0 8 20.500h8a2.500 2.500 0 0 0 2.500-2.500V8.500z"/><path d="M13.500 3.500v5h5M9 13h6M9 16.500h4"/>',
  data: '<rect x="3.500" y="4.500" width="17" height="15" rx="3.500"/><path d="M3.500 9.500h17M3.500 14.500h17M9.500 9.500v10"/>', subtitle: '<rect x="3" y="5" width="18" height="14" rx="4"/><path d="M7 15h5M15 15h2M7 11.500h2M12 11.500h5"/>',
  archive: '<rect x="3.500" y="4" width="17" height="5" rx="1.800"/><path d="M5 9v8.500A2.500 2.500 0 0 0 7.500 20h9a2.500 2.500 0 0 0 2.500-2.500V9M10 13h4"/>', font: '<path d="M4 18.500 9.500 5.500 15 18.500M6 14h7"/><path d="M20.500 18.500v-6M20.500 15.500a2.300 3 0 1 1-4.600 0 2.300 3 0 0 1 4.600 0"/>',
  x: '<path d="m7 7 10 10M17 7 7 17"/>', down: '<path d="M12 4v12M7 11.500l5 5 5-5M5.500 20.500h13"/>', retry: '<path d="M19 12a7 7 0 1 1-2-5l2 2M19 4.500V9h-4.500"/>',
};
const svg = (n, c = '') => `<svg viewBox="0 0 24 24" class="${c}" aria-hidden="true">${I[n]}</svg>`;
const KINDS = ['video', 'audio', 'image', 'document', 'data', 'subtitle', 'archive', 'font'];

const nf = { format: n => n.toLocaleString(lang.now, { maximumFractionDigits: 1 }) };
const size = b => { let i = 0; while (b >= 1000 && i < 3) { b /= 1024; i++; } return `${nf.format(i ? b : Math.round(b))} ${['B', 'KB', 'MB', 'GB'][i]}`; };
const time = s => { s = Math.round(s); const h = s / 3600 | 0, m = s % 3600 / 60 | 0, z = String(s % 60).padStart(2, 0); return h ? `${h}:${String(m).padStart(2, 0)}:${z}` : `${m}:${z}`; };
const extOf = n => (/\.(tar\.(?:gz|bz2|xz)|[^.]+)$/i.exec(n)?.[1] || '?').toLowerCase();
const busy = f => f.s === 'queued' || f.s === 'running';
async function api(path, o = {}) {
  const r = await fetch(path, { ...o, headers: { 'X-Convert': '1' } });
  if (r.status === 204) return null;
  const j = await r.json().catch(() => ({ error: 'noReply' }));
  if (!r.ok) throw Object.assign(new Error('api'), { say: j.error });
  return j;
}
const drop = path => api(path, { method: 'DELETE' }).catch(() => { });

/* ============================================================ durum */
const files = new Map();
let mode = 'home', kind = 'video', quality = 'high', seq = 0, F = null;
const target = {}, chosen = new Map();      // tür başına hedef, kullanıcının elle seçtikleri
const stage = createStage($('#gl'));

/* ============================================================ yüzeyler */
const A = $('#A'), B = $('#B'), go = $('#go'), seg = $('#seg'), tabs = $('#tabs'), plus = $('#plus'), sheet = $('#sheet'), arrow = $('#arrow'), rows = $('#rows');
function surface(el, group, bevel, frost, response, damping) {
  const s = { el, group, bevel, frost, r: 40, tint: 0 };
  for (const k of ['x', 'y', 'w', 'h']) s[k] = new Spring(0, response, damping);
  s.boost = new Spring(0, .38, .42);        // basınca, dosya gelince şişme
  return s;
}
const U = {
  a: surface(A, 0, 34, 2.2, .62, .72), b: surface(B, 0, 34, 2.2, .7, .7), link: surface(null, 0, 26, 1.8, .5, .6),
  go: surface(go, 2, 20, 3, .6, .74), seg: surface(seg, 3, 15, 3.4, .62, .78), tabs: surface(tabs, 1, 20, 3.2, .56, .78),
  plus: surface(plus, 1, 18, 3.2, .66, .62), sheet: surface(sheet, 4, 24, 5, .66, .8),
};
U.go.tint = 1;
const list = Object.values(U);
const fill = { a: new Spring(0, .55, .8), b: new Spring(0, .6, .75), flow: new Spring(0, .5, .9), slosh: new Spring(0, .5, .16) };
const hint = { x: new Spring(0, .25, .8), y: new Spring(0, .25, .8), r: new Spring(0, .45, .55), pull: new Spring(0, .5, .6) };
const lens = { x: new Spring(0, .38, .72), grow: new Spring(0, .34, .6) };
let tw = 78, tabKinds = KINDS, jumpNext = true;

function put(s, x, y, w, h, r) {
  s.x.to = x; s.y.to = y; s.w.to = w / 2; s.h.to = h / 2; s.r = r;
  if (jumpNext) for (const k of ['x', 'y', 'w', 'h']) s[k].snap(s[k].to);
}
function layout() {
  const W = innerWidth, H = innerHeight, wide = W >= 900, home = mode === 'home';
  const shown = [...files.values()].filter(f => f.kind === kind || !f.kind && kindGuess(f) === kind);
  let t, gap, cx, cy;
  if (home) {
    t = clamp(Math.min(W * (wide ? .19 : .385), H * .33), 120, 280); gap = t * .32; cx = W / 2; cy = H * (wide ? .43 : .40);
    tw = wide ? 80 : Math.min(80, (W - 28) / 8);
    const g = cy + t / 2 + (wide ? 82 : 64);
    put(U.go, cx, g, wide ? 306 : 270, 66, 33); put(U.seg, cx, g, 0, 0, 10); put(U.sheet, cx + (t + gap) / 2, cy, 0, 0, 10);
  } else if (wide) {
    const block = Math.min(1160, W - 72), left = (W - block) / 2, lw = 380, mid = (H - 40) / 2 - 8;
    t = Math.min(166, H * .24); gap = lw - 2 * t; cx = left + lw / 2; cy = mid - 78;
    put(U.seg, cx, cy + t / 2 + 58, lw, 52, 26); put(U.go, cx, cy + t / 2 + 130, lw, 66, 33);
    const sw = block - lw - 44, max = H - 200, h = clamp(shown.length * 72 + 16, t + 164, max);
    put(U.sheet, left + lw + 44 + sw / 2, clamp(cy - t / 2 + h / 2, 68 + h / 2, H - 116 - h / 2), sw, h, 40);
    tw = 80;
  } else {
    t = clamp(H * .15, 96, 124); gap = 52; cx = W / 2; cy = 70 + t / 2;
    const top = cy + t / 2 + 20, bottom = H - 212, h = clamp(shown.length * 72 + 16, 88, bottom - top);
    put(U.sheet, cx, top + h / 2, W - 20, h, 32); put(U.seg, cx, H - 180, W - 20, 46, 23); put(U.go, cx, H - 121, W - 20, 58, 29);
    tw = Math.min(72, (W - 96) / Math.max(1, tabKinds.length));
  }
  put(U.a, cx - (t + gap) / 2, cy, t, t, t * .26); put(U.b, cx + (t + gap) / 2, cy, t, t, t * .26);
  put(U.link, cx, cy, gap + t * .7, wide || home ? t * .2 : 30, 14);
  const n = tabKinds.length, tabW = n * tw + 8, th = wide ? 68 : 62, ps = wide ? 64 : 58, ty = H - (wide ? 26 : 16) - th / 2;
  const shift = home ? 0 : (ps + 12) / 2;
  put(U.tabs, W / 2 - shift, ty, tabW, th, th / 2);
  put(U.plus, home ? W / 2 + tabW / 2 - 40 : W / 2 - shift + tabW / 2 + 12 + ps / 2, ty, home ? 0 : ps, home ? 0 : ps, home ? 10 : ps / 2);
  tabs.style.setProperty('--tw', `${tw}px`);
  for (const s of [U.go, U.seg, U.tabs, U.sheet]) if (s !== U.seg && s !== U.sheet || !home) { s.el.style.width = `${s.w.to * 2}px`; s.el.style.height = `${s.h.to * 2}px`; }
  if (!lens.held) aimLens();
  if (jumpNext) { lens.x.snap(lens.x.to); jumpNext = false; }
  if (!home) requestAnimationFrame(() => movePill());
}
addEventListener('resize', () => { stage.resize(); jumpNext = true; closePop(true); layout(); movePill(true); });

/* ============================================================ kare döngüsü */
const mouse = { x: new Spring(0, .7, .9), y: new Spring(0, .7, .9) };
addEventListener('pointermove', e => {
  mouse.x.to = e.clientX / innerWidth - .5; mouse.y.to = e.clientY / innerHeight - .5; stage.mouse = [e.clientX, e.clientY];
}, { passive: true });
document.addEventListener('pointerleave', () => { mouse.x.to = mouse.y.to = 0; stage.mouse = [-999, -999]; });

const wheelA = new Wheel(A.firstElementChild, { onpick: () => { }, onopen: () => { } });
const wheelB = new Wheel(B.firstElementChild, { onpick: f => pick(f), onopen: () => openPop(B) });
wheelA.touched = wheelB.touched = () => { demoUntil = Infinity; };

let last = performance.now(), drawn = last, T = 0;
function frame(now) {
  requestAnimationFrame(frame);
  const dt = Math.min((now - last) / 1000, .05); last = now; T += dt;
  for (const s of list) { s.x.step(dt); s.y.step(dt); s.w.step(dt); s.h.step(dt); s.boost.step(dt); }
  for (const g of [fill, hint, lens, mouse]) for (const k in g) g[k]?.step?.(dt);
  wheelA.step(dt); wheelB.step(dt); flights.forEach(f => f(dt)); isl.step(dt);
  const mx = mouse.x.x, my = mouse.y.x, still = motion.on ? 1 : 0;
  const len = Math.hypot(.5 + mx * -1.6, .86 + my * -1.1); stage.light = [-(.5 - mx * 1.6) / len, -(.86 - my * 1.1) / len];
  // Karolar hafifçe yüzer; imlece ve sürüklenen dosyaya doğru esner
  const home = mode === 'home' ? 1 : .35, f = still * home * 7;
  const pos = s => [s.x.x, s.y.x, Math.max(0, s.w.x * (1 + s.boost.x)), Math.max(0, s.h.x * (1 + s.boost.x))];
  const pa = pos(U.a), pb = pos(U.b), pl = pos(U.link);
  pa[0] += mx * 16 * home; pa[1] += Math.sin(T * 1.15) * f + my * 14 * home; pb[0] += mx * 22 * home; pb[1] += Math.sin(T * 1.15 + 1.9) * f + my * 19 * home;
  const pull = hint.pull.x;
  if (Math.abs(pull) > .002) { const dx = hint.x.x - pa[0], dy = hint.y.x - pa[1], l = Math.hypot(dx, dy) + 1, k = pull * 30 * Math.min(1, l / 200); pa[0] += dx / l * k; pa[1] += dy / l * k; }
  pl[0] = (pa[0] + pb[0]) / 2; pl[1] = (pa[1] + pb[1]) / 2;
  const flow = fill.flow.x; pl[3] *= 1 + flow * .45 + .1 * Math.sin(T * 2.1) * still;
  const P = [pa, pb, pl, pos(U.go), pos(U.seg), pos(U.tabs), pos(U.plus), pos(U.sheet)];
  list.forEach((s, i) => {
    stage.S.set(P[i], i * 4);
    stage.P.set([Math.min(s.r, P[i][2], P[i][3]), s.group, Math.min(s.bevel, P[i][3] * .8), s.frost], i * 4);
    stage.F.set([-1, s.tint, 0, 0], i * 4);
  });
  const sl = fill.slosh.x * 7 + Math.abs(U.a.y.v) * .006;
  stage.F.set([clamp(fill.a.x, 0, 1), 0, 0, sl], 0); stage.F.set([clamp(fill.b.x, 0, 1), 0, 0, sl], 4); stage.F.set([flow > .05 ? 1 : 0, 0, 0, 0], 8);
  // Akış: damlalar köprüden soldan sağa pompalanır
  stage.D.fill(0);
  if (flow > .02) for (let i = 0; i < DROPS - 1; i++) {
    const q = (T * .95 + i / (DROPS - 1)) % 1, e = q * q * (3 - 2 * q), r = Math.sin(q * Math.PI);
    stage.D.set([mix(pa[0] + pa[2] * .5, pb[0] - pb[2] * .5, e), pl[1] + Math.sin(q * 9 + i * 2) * 5, (pl[3] * (.75 + .55 * (i % 3) / 2)) * r * flow], i * 3);
  }
  if (hint.r.x > 1) stage.D.set([hint.x.x, hint.y.x, hint.r.x], (DROPS - 1) * 3);
  // İçerik camla aynı karede taşınır
  const tile = (el, p) => { el.style.transform = `translate(${p[0] - 120}px, ${p[1] - 120}px) scale(${p[2] / 120}) perspective(900px) rotateY(${mx * 9 * still}deg) rotateX(${-my * 9 * still}deg)`; };
  tile(A, pa); tile(B, pb);
  arrow.style.transform = `translate(${pl[0] - 14 + Math.sin(T * 2.6) * 2.5 * still}px, ${pl[1] - 14}px)`; arrow.style.opacity = 1 - clamp(flow * 1.6, 0, 1);
  for (const [s, p] of [[U.go, P[3]], [U.seg, P[4]], [U.tabs, P[5]], [U.sheet, P[7]]]) {
    const w = s.w.to * 2, h = s.h.to * 2;
    s.el.style.transform = `translate(${p[0] - w / 2}px, ${p[1] - h / 2}px) scale(${1 + s.boost.x})`;
  }
  plus.style.transform = `translate(${P[6][0] - plus.offsetWidth / 2}px, ${P[6][1] - plus.offsetHeight / 2}px) scale(${P[6][2] / Math.max(1, U.plus.w.to)})`;
  drawLens(P[5]);
  stage.stir = clamp(flow + pull * .7, 0, 1);
  if (now - drawn < 5) return;
  stage.draw((now - drawn) / 1000 > .2 ? .016 : (now - drawn) / 1000); drawn = now;
}

/* ============================================================ sekmeler ve mercek */
const rowMain = tabs.querySelector('.row'), lensEl = $('#lens'), rowLens = lensEl.firstElementChild;
for (const k of KINDS) {
  const h = `${svg(k)}<span data-t="${k}"></span>`;
  rowMain.insertAdjacentHTML('beforeend', `<button type="button" class="tab" data-k="${k}" data-a="${k}">${h}</button>`);
  rowLens.insertAdjacentHTML('beforeend', `<span class="tab" data-k="${k}">${h}</span>`);
}
function paintTabs() {
  tabKinds = mode === 'home' ? KINDS : KINDS.filter(k => [...files.values()].some(f => (f.kind || kindGuess(f)) === k));
  if (!tabKinds.length) tabKinds = KINDS;
  for (const t of tabs.querySelectorAll('.tab')) {
    const k = t.dataset.k, i = tabKinds.indexOf(k), n = mode === 'home' ? 0 : [...files.values()].filter(f => (f.kind || kindGuess(f)) === k).length;
    t.classList.toggle('off', i < 0);
    t.style.setProperty('--i', i < 0 ? clamp(KINDS.indexOf(k), 0, tabKinds.length - 1) : i);
    let s = t.querySelector('sup');
    if (n && !s) { s = document.createElement('sup'); t.append(s); anim(s, [{ scale: 0 }, { scale: 1 }], bounce); }
    if (s && !n) s.remove(); else if (s && s.textContent !== String(n)) { s.textContent = n; }
    if (t.tagName === 'BUTTON') t.setAttribute('aria-current', k === kind);
  }
}
const aimLens = () => { lens.x.to = 4 + Math.max(0, tabKinds.indexOf(kind)) * tw + tw / 2; };
function drawLens(p) {
  const g = lens.grow.x, stretch = clamp(Math.abs(lens.x.v) / 2600, 0, .35), h = p[3] * 2;
  const lw = (tw - 2) * (1 + g * .2 + stretch), lh = (h - 10) * (1 + g * .26 - stretch * .35), lx = lens.x.x, left = p[0] - p[2];
  stage.lens = [left + lx, p[1], lw / 2, lh / 2];
  const z = 1.06 + g * .2, H = U.tabs.h.to * 2;
  lensEl.style.cssText = `width:${lw}px;height:${lh}px;border-radius:${lh / 2}px;transform:translate(${lx - lw / 2}px,${(H - lh) / 2}px)`;
  // Merceğin altındaki asıl simgeler gizlenir; yalnızca büyütülmüş kopya görünür
  const cut = `linear-gradient(90deg,#000 ${lx - lw / 2 + 5}px,transparent ${lx - lw / 2 + 9}px,transparent ${lx + lw / 2 - 9}px,#000 ${lx + lw / 2 - 5}px)`;
  rowMain.style.maskImage = cut;
  rowLens.style.cssText = `width:${tabKinds.length * tw + 8}px;height:${H}px;transform:translate(${lw / 2 - lx * z}px,${lh / 2 - H / 2 * z}px) scale(${z})`;
}
tabs.addEventListener('pointerdown', e => {
  if (e.button) return;
  tabs.setPointerCapture(e.pointerId); demoUntil = Infinity;
  lens.held = true; lens.grow.to = 1; lens.from = e.clientX; drag(e);
});
const localX = e => clamp(e.clientX - tabs.getBoundingClientRect().left, 4 + tw / 2, 4 + (tabKinds.length - .5) * tw);
const drag = e => { lens.x.to = localX(e); const k = tabKinds[clamp(Math.floor((lens.x.to - 4) / tw), 0, tabKinds.length - 1)]; if (k !== kind) setKind(k); };
tabs.addEventListener('pointermove', e => { if (lens.held) drag(e); });
for (const ev of ['pointerup', 'pointercancel']) tabs.addEventListener(ev, () => { if (!lens.held) return; lens.held = false; lens.grow.to = 0; aimLens(); });
tabs.addEventListener('click', e => { const t = e.target.closest('button'); if (t && e.detail === 0) { demoUntil = Infinity; setKind(t.dataset.k); } });

function formatsOf(k) {
  const own = [...files.values()].filter(f => f.kind === k && f.info);
  const groups = own.length ? own.map(f => f.info.groups) : [F?.[k].groups || []];
  return [...new Set(groups.flat().flatMap(g => g.formats))];
}
function setKind(k, x, y) {
  const changed = k !== kind; kind = k;
  paintTabs(); layout(); syncWheels();
  if (!changed) return;
  const i = tabKinds.indexOf(k);
  stage.tone(k, x ?? U.tabs.x.to - U.tabs.w.to + 4 + (i + .5) * tw, y ?? U.tabs.y.to);
  root.style.setProperty('--hot', `rgb(${TONES[k][2].map(v => Math.round(v * 255))})`);
  U.a.boost.v += 1.1; U.b.boost.v += 1.3; fill.slosh.v += 6;
  if (mode === 'files') { rows.scrollTop = 0; filterRows(true); }
}
function syncWheels() {
  if (!F) return;
  const own = [...files.values()].filter(f => (f.kind || kindGuess(f)) === kind);
  const src = own.length ? [...new Set(own.map(f => f.info?.ext || extOf(f.name)))] : F[kind].in;
  wheelA.locked = mode === 'files'; wheelA.el.classList.toggle('fixed', wheelA.locked); wheelA.el.tabIndex = wheelA.locked ? -1 : 0;
  wheelA.set(src, src.includes(wheelA.value) ? wheelA.value : src[0]);
  const out = formatsOf(kind);
  if (out.includes(chosen.get(kind))) target[kind] = chosen.get(kind);
  if (!out.includes(target[kind])) target[kind] = own.find(f => f.target)?.target || F[kind].target;
  wheelB.set(out, target[kind]);
}

/* Ana ekranda tekerlekler kendi kendine döner; dokununca durur */
let demoUntil = 0;
setInterval(() => {
  if (!F || document.hidden || !motion.on) return;
  if (mode === 'files') { if (wheelA.items.length > 1) wheelA.show(wheelA.at(wheelA.s.to + 1)); return; }
  if (demoUntil === Infinity || dragging || pop.open) return;
  const any = a => a[Math.random() * a.length | 0], common = F[kind].in.slice(0, 9);
  wheelA.show(any(common), 0); setTimeout(() => { if (mode === 'home' && demoUntil !== Infinity) wheelB.show(any(formatsOf(kind).slice(0, 14)), 1); }, 220);
  fill.slosh.v += 3;
}, 2600);

/* ============================================================ ada */
const islEl = $('#island'), isl = { w: new Spring(196, .5, .68), h: new Spring(38, .46, .72), key: '', step(dt) {
  this.w.step(dt); this.h.step(dt); islEl.style.width = `${this.w.x}px`; islEl.style.height = `${this.h.x}px`; islEl.style.borderRadius = `${Math.min(30, this.h.x / 2)}px`;
} };
function island(key, html, w, h) {
  if (key !== isl.key) {
    const old = islEl.lastElementChild, now = document.createElement('div');
    now.className = h > 40 ? 'isl wide' : 'isl'; now.innerHTML = html; islEl.append(now);
    anim(old, [{ opacity: 1, filter: 'blur(0)', transform: 'none' }, { opacity: 0, filter: 'blur(8px)', transform: 'scale(.8)' }], { duration: 170, fill: 'forwards' }).finished.finally(() => old.remove());
    anim(now, [{ opacity: 0, filter: 'blur(10px)', transform: 'scale(.72)' }, { opacity: 1, filter: 'blur(0)', transform: 'none' }], { ...smooth, delay: 70 });
    isl.key = key;
  }
  isl.w.to = Math.min(w, innerWidth - (innerWidth < 600 ? 130 : 40)); isl.h.to = h;
  return islEl.lastElementChild;
}
const bars = '<div class="wavebars"><i></i><i></i><i></i><i></i><i></i></div>';
const tick = bad => `<svg viewBox="0 0 24 24" class="check ${bad ? 'bad' : ''}"><circle cx="12" cy="12" r="11"/><path d="${bad ? 'M12 6.500v6.500M12 17v.1' : 'm7.500 12.500 3 3 6-6.500'}"/></svg>`;
let islHold = 0, islTimer;
function paintIsland() {
  clearTimeout(islTimer);
  const all = [...files.values()], up = all.filter(f => f.s === 'up' || f.s === 'check'), run = all.filter(busy);
  if (dragging) return island('drag', tx('letGo'), 150, 40);
  if (run.length || flowing) {
    const el = island('run', `${bars}<div class="grow"><b></b><small></small></div><em></em>`, 330, 60), p = progress();
    el.querySelector('b').textContent = tx('converting'); el.querySelector('small').textContent = batch.length > 1 ? tx('ofFiles', batch.filter(f => !busy(f)).length, batch.length) : batch[0]?.name || '';
    el.querySelector('em').textContent = tx('pct', Math.round(p * 100)); return;
  }
  if (performance.now() < islHold) { islTimer = setTimeout(paintIsland, islHold - performance.now() + 20); return; }
  if (up.length) { const el = island('up', `${bars}<div class="grow"><b></b></div>`, 250, 48); el.querySelector('b').textContent = tx('adding', up.length); return; }
  island('idle', '<span class="mark"><i></i><i></i></span>ConvertAnything', 186, 38);
}

/* ============================================================ dosya ekleme */
const picker = $('#file'); let dragging = false, leave;
const GUESS = {};
const kindGuess = f => GUESS[extOf(f.name)] || 'document';
plus.onclick = () => { U.plus.boost.v += 4; picker.click(); };
picker.onchange = () => { const s = mode === 'home' ? U.go : U.plus; add([...picker.files], s.x.x, s.y.x); picker.value = ''; };
const hasFiles = e => [...(e.dataTransfer?.types || [])].includes('Files');
addEventListener('dragover', e => {
  if (!hasFiles(e)) return;
  e.preventDefault(); e.dataTransfer.dropEffect = 'copy'; clearTimeout(leave);
  if (!dragging) { dragging = true; closePop(); hint.x.snap(e.clientX); hint.y.snap(e.clientY); hint.pull.to = 1; U.a.boost.to = .1; paintIsland(); }
  hint.x.to = e.clientX; hint.y.to = e.clientY; hint.r.to = 40; stage.mouse = [e.clientX, e.clientY];
  leave = setTimeout(endDrag, 200);
});
function endDrag() { clearTimeout(leave); dragging = false; hint.r.to = 0; hint.pull.to = 0; U.a.boost.to = 0; paintIsland(); }
addEventListener('drop', async e => {
  if (!hasFiles(e)) return;
  e.preventDefault();
  const ent = [...e.dataTransfer.items].map(i => i.webkitGetAsEntry?.()), fs = [...e.dataTransfer.files], { clientX: x, clientY: y } = e;
  endDrag(); stage.ripple(x, y, 1);
  add(ent.some(i => i?.isDirectory) ? await walk(ent) : fs, x, y);
});
async function walk(entries) {
  const out = [];
  for (const e of entries) {
    if (e?.isFile) out.push(await new Promise((y, n) => e.file(y, n)));
    else if (e?.isDirectory) { const r = e.createReader(), kids = []; for (let b; (b = await new Promise((y, n) => r.readEntries(y, n))).length;) kids.push(...b); out.push(...await walk(kids)); }
  }
  return out.filter(f => !f.name.startsWith('.'));
}
addEventListener('paste', e => { if (e.clipboardData?.files.length) add([...e.clipboardData.files], innerWidth / 2, innerHeight / 2); });

// Eklenen dosyalar kavis çizerek kaynak karosuna uçar ve içine karışır
const flights = new Set();
function fly(name, x, y, delay) {
  if (!motion.on) return;
  const el = document.createElement('div'); el.className = 'doc fly'; el.textContent = extOf(name).toUpperCase().slice(0, 5); body.append(el);
  let t = -delay; const a = (Math.random() - .5) * 2.4 - Math.PI / 2, sx = x, sy = y, bx = x + Math.cos(a) * 230, by = y + Math.sin(a) * 170, dur = .62;
  el.style.opacity = 0;
  const step = dt => {
    t += dt; if (t < 0) return;
    const q = Math.min(1, t / dur), e = q * q * (2.2 - 1.2 * q), u = 1 - e, ex = U.a.x.x, ey = U.a.y.x;
    const px = u * u * sx + 2 * u * e * bx + e * e * ex, py = u * u * sy + 2 * u * e * by + e * e * ey;
    el.style.opacity = Math.min(1, q * 8) * (q > .86 ? (1 - q) / .14 : 1);
    el.style.transform = `translate(${px}px,${py}px) rotate(${Math.sin(q * 5 + a) * 16}deg) scale(${Math.min(1, .3 + q * 4) * (1 - .55 * e)})`;
    if (q >= 1) { flights.delete(step); el.remove(); U.a.boost.v += 1.7; fill.slosh.v += 9; stage.ripple(ex, ey, .45); }
  };
  flights.add(step);
}

const waiting = []; let uploading = 0;
function add(fs, x, y) {
  if (!fs.length) return;
  demoUntil = Infinity;
  const fresh = fs.map(file => {
    const f = { id: ++seq, file, name: file.name, s: 'up', p: 0, el: document.createElement('li') };
    files.set(f.id, f); build(f); return f;
  });
  const first = mode === 'home';
  fresh.slice(0, 9).forEach((f, i) => fly(f.name, x, y, i * .055));
  mode = body.dataset.mode = 'files';
  setKind(kindGuess(fresh[0]), U.a.x.x, U.a.y.x);
  rows.prepend(...fresh.map(f => f.el));
  filterRows(false);
  fresh.filter(f => !f.el.hidden).slice(0, 14).forEach((f, i) => anim(f.el, [{ opacity: 0, transform: 'translateY(46px) scale(.9)', filter: 'blur(8px)' }, { opacity: 1, transform: 'none', filter: 'blur(0)' }], { ...smooth, delay: (first && motion.on ? 330 : 60) + i * 48 }));
  if (first && motion.on) { anim(seg, [{ opacity: 0 }, { opacity: 1 }], { duration: 300, delay: 240, fill: 'backwards' }); anim(plus, [{ opacity: 0 }, { opacity: 1 }], { duration: 260, delay: 180, fill: 'backwards' }); }
  waiting.push(...fresh); pump(); refresh();
}
function build(f) {
  f.el.className = 'f'; f.el.title = f.name;
  f.el.innerHTML = `<div class="doc"></div><p><b></b><span></span></p><button type="button" class="chip tap" aria-haspopup="dialog"><span></span></button><div class="slot"></div><button type="button" class="x tap">${svg('x')}</button>`;
  const [doc, p, chip, slot, x] = f.el.children;
  f.ui = { doc, meta: p.lastElementChild, chip, slot, x };
  doc.textContent = extOf(f.name).toUpperCase().slice(0, 5); p.firstElementChild.textContent = f.name;
  chip.onclick = () => openPop(chip, f); x.onclick = () => remove(f);
  paint(f);
}
function pump() {
  while (uploading < 4 && waiting.length) {
    const f = waiting.shift(); if (!files.has(f.id)) continue;
    uploading++; upload(f).finally(() => { uploading--; pump(); });
  }
}
const upload = f => new Promise(done => {
  const x = f.xhr = new XMLHttpRequest();
  x.open('PUT', '/api/files'); x.setRequestHeader('X-Convert', '1'); x.setRequestHeader('X-File-Name', encodeURIComponent(f.name));
  x.upload.onprogress = e => { f.p = e.loaded / e.total; if (f.p >= 1) f.s = 'check'; paint(f); };
  x.onloadend = () => {
    f.xhr = null; let r = {}; try { r = JSON.parse(x.responseText); } catch { }
    if (!files.has(f.id)) { if (r.id) drop(`/api/files/${r.id}`); return done(); }
    if (x.status === 200) {
      Object.assign(f, { srv: r.id, info: r, kind: r.kind, s: r.target ? 'ready' : 'error', error: r.target ? '' : 'none' });
      f.target = allows(f, chosen.get(f.kind)) ? chosen.get(f.kind) : r.target;
      if (!chosen.has(f.kind)) target[f.kind] = f.target;
      if (f.info.ext.length < 6) f.ui.doc.textContent = f.info.ext.toUpperCase();
      thumb(f);
      if (![...files.values()].some(o => (o.kind || kindGuess(o)) === kind)) setKind(f.kind); else filterRows(false);
    } else { f.s = 'error'; f.lost = !x.status; f.error = r.error || 'offline'; }
    paint(f); paintTabs(); layout(); syncWheels(); refresh(); done();
  };
  x.send(f.file);
});
const allows = (f, t) => f.info?.groups.some(g => g.formats.includes(t));
function thumb(f) {
  if (!['jpg', 'png', 'webp', 'gif', 'avif', 'svg', 'bmp', 'ico'].includes(f.info.ext) || f.file.size > 4e7) return;
  const im = new Image(), u = URL.createObjectURL(f.file); im.alt = '';
  im.onload = () => { f.ui.doc.append(im); anim(im, [{ opacity: 0, scale: 1.4 }, { opacity: 1, scale: 1 }], smooth); URL.revokeObjectURL(u); }; im.onerror = () => URL.revokeObjectURL(u); im.src = u;
}

/* ============================================================ satırlar */
function filterRows(slide) {
  let i = 0;
  for (const el of rows.children) {
    const f = [...files.values()].find(o => o.el === el); if (!f) continue;
    const off = (f.kind || kindGuess(f)) !== kind;
    el.hidden = off;
    if (!off && slide && i < 12) anim(el, [{ opacity: 0, transform: 'translateX(60px)', filter: 'blur(6px)' }, { opacity: 1, transform: 'none', filter: 'blur(0)' }], { ...smooth, delay: i++ * 38 });
  }
}
function swap(el, text) {
  if (el.textContent === text) return;
  const had = el.textContent; el.textContent = text;
  if (had) anim(el, [{ opacity: 0, transform: 'translateY(13px)', filter: 'blur(4px)' }, { opacity: 1, transform: 'none', filter: 'blur(0)' }], quick);
}
function paint(f) {
  const { meta, chip, slot, x } = f.ui, i = f.info, s = f.s;
  f.el.dataset.s = s;
  const base = [size(f.file.size)]; if (i?.duration) base.push(time(i.duration)); else if (i?.pages) base.push(tx('pages', i.pages)); else if (i?.width) base.push(`${i.width} × ${i.height}`);
  meta.textContent = s === 'up' || s === 'running' ? tx(s, Math.round(f.p * 100)) : s === 'check' || s === 'queued' ? tx(s) : s === 'error' ? say(f.error) : s === 'done' ? `${size(f.file.size)} → ${size(f.out.size)}, ${nf.format(Math.max(.1, f.out.seconds))} ${tx('sec')}` : base.join(', ');
  chip.style.visibility = f.target ? '' : 'hidden'; chip.disabled = busy(f);
  if (f.target) { swap(chip.firstElementChild, f.target.toUpperCase()); chip.setAttribute('aria-label', tx('change', f.target.toUpperCase())); }
  x.setAttribute('aria-label', tx(busy(f) ? 'stop' : 'remove'));
  const want = s === 'done' ? 'done' : s === 'error' ? (f.lost || f.srv && f.target ? 'retry' : '') : s === 'ready' ? '' : 'ring';
  if (slot.dataset.v !== want) {
    slot.dataset.v = want;
    slot.innerHTML = want === 'ring' ? '<div class="ring"><svg class="r" viewBox="0 0 38 38"><circle cx="19" cy="19" r="15.900" pathLength="100"/><circle cx="19" cy="19" r="15.900" pathLength="100"/></svg></div>' : want ? `<button type="button" class="ring solid tap">${svg(want === 'done' ? 'down' : 'retry')}</button>` : '';
    const el = slot.firstElementChild;
    if (el) anim(el, [{ transform: 'scale(0) rotate(-90deg)' }, { transform: 'none' }], bounce);
    if (want === 'done') { el.setAttribute('aria-label', tx('dlOne', f.out.name)); el.onclick = () => save(`/api/jobs/${f.job}/download`); }
    if (want === 'retry') { el.setAttribute('aria-label', tx('retry')); el.onclick = () => { if (f.srv) return convert([f]); f.s = 'up'; f.p = 0; f.lost = false; paint(f); waiting.push(f); pump(); refresh(); }; }
    if (s === 'error') anim(f.el, [0, -10, 8, -5, 3, 0].map(v => ({ transform: `translateX(${v}px)` })), { duration: 440 });
  }
  if (want === 'ring') slot.firstElementChild.style.setProperty('--p', s === 'queued' || s === 'check' ? .25 : f.p);
}
function remove(f) {
  if (busy(f)) { drop(`/api/jobs/${f.job}`); f.job = null; f.s = 'ready'; f.p = 0; paint(f); refresh(); return; }
  files.delete(f.id); f.xhr?.abort(); if (f.srv) drop(`/api/files/${f.srv}`);
  const el = f.el, near = el.nextElementSibling || el.previousElementSibling;
  el.style.pointerEvents = 'none';
  const later = [...rows.children].filter(e => !e.hidden && e !== el && e.offsetTop > el.offsetTop);
  anim(el, [{ opacity: 1, transform: 'none', filter: 'blur(0)' }, { opacity: 0, transform: 'translateX(-70px) scale(.9)', filter: 'blur(8px)' }], { duration: 200, easing: 'cubic-bezier(.4,0,1,1)', fill: 'forwards' }).finished.finally(() => {
    el.remove(); later.slice(0, 14).forEach((e, i) => anim(e, [{ transform: 'translateY(72px)' }, { transform: 'none' }], { ...smooth, delay: i * 14 }));
  });
  near?.querySelector('.x').focus({ preventScroll: true, focusVisible: false });
  if (!files.size) goHome();
  else if (![...files.values()].some(o => (o.kind || kindGuess(o)) === kind)) setKind(KINDS.find(k => [...files.values()].some(o => (o.kind || kindGuess(o)) === k)));
  else { paintTabs(); layout(); syncWheels(); }
  refresh();
}
function goHome() {
  mode = body.dataset.mode = 'home'; chosen.clear(); demoUntil = 0; fill.b.to = fill.a.to = 0;
  paintTabs(); layout(); syncWheels(); stage.ripple(U.go.x.x, U.go.y.x, .8);
}

/* ============================================================ dönüştürme */
let batch = [], polling = false, flowing = false, flowFrom = 0;
const progress = () => batch.length ? batch.reduce((a, f) => a + (busy(f) ? f.p : 1), 0) / batch.length : 0;
async function convert(fs) {
  if (!batch.some(busy)) batch = [];
  batch = [...new Set([...batch, ...fs])];
  for (const f of fs) { f.s = 'queued'; f.p = 0; f.error = ''; f.out = null; paint(f); }
  flowing = true; flowFrom = performance.now(); fill.flow.to = 1; fill.a.to = 1; fill.a.v = 6; fill.b.to = .02; fill.slosh.v += 16; U.a.boost.v += 1.6;
  stage.ripple(U.a.x.x, U.a.y.x, .7); refresh();
  await Promise.all(fs.map(async f => {
    try {
      const j = await api('/api/jobs', { method: 'POST', body: JSON.stringify({ file: f.srv, target: f.target, quality }) });
      if (f.s === 'queued') f.job = j.id; else drop(`/api/jobs/${j.id}`);
    } catch (e) { f.s = 'error'; f.error = e.say || 'offline'; paint(f); }
  }));
  refresh(); if (!polling) poll();
}
async function poll() {
  polling = true;
  for (let miss = 0; ;) {
    const live = [...files.values()].filter(f => busy(f) && f.job); if (!live.length) break;
    try {
      const all = {}; for (let i = 0; i < live.length; i += 50) Object.assign(all, await api(`/api/jobs?ids=${live.slice(i, i + 50).map(f => f.job)}`));
      miss = 0;
      for (const f of live) {
        const j = all[f.job]; if (!j || !busy(f)) continue;
        f.s = j.state === 'cancelled' ? 'ready' : j.state; f.p = j.progress; f.error = j.error || ''; if (f.s === 'done') f.out = j;
        paint(f);
      }
    } catch { if (++miss > 12) for (const f of live) { f.s = 'error'; f.error = 'lost'; paint(f); } }
    const p = progress(); if (performance.now() - flowFrom > 280) { fill.a.to = 1 - p; fill.b.to = Math.max(.02, p); }
    refresh(); await new Promise(r => setTimeout(r, 110));
  }
  polling = false;
  // Çok hızlı biten işlerde bile sıvının karşıya geçişi görünsün
  const wait = motion.on ? Math.max(0, 1150 - (performance.now() - flowFrom)) : 0;
  if (wait) { setTimeout(() => { if (!polling) { fill.a.to = 0; fill.b.to = 1; } }, Math.max(0, wait - 850)); }
  setTimeout(finish, wait);
}
function finish() {
  if (polling || batch.some(busy)) return;
  flowing = false; fill.flow.to = 0; fill.a.to = 0;
  const ok = batch.filter(f => f.s === 'done' && files.has(f.id)).length, bad = batch.filter(f => f.s === 'error').length;
  if (ok || bad) {
    fill.b.to = ok ? 1 : 0; fill.slosh.v += 14; U.b.boost.v += 2.6; U.go.boost.v += 1.4;
    stage.ripple(U.b.x.x, U.b.y.x, 1); setTimeout(() => stage.ripple(U.b.x.x, U.b.y.x, .6), 190);
    islHold = performance.now() + 2600;
    island(`done${Date.now()}`, `${tick(!ok)}<div class="grow">${ok ? tx('ready', ok) : tx('failed')}${ok && bad ? `<small>${tx('trouble', bad)}</small>` : ''}</div>`, 236, 56);
    setTimeout(() => { if (!flowing) fill.b.to = 0; }, 1900);
  } else fill.b.to = 0;
  refresh();
}
function save(url) { const a = document.createElement('a'); a.href = url; a.download = ''; body.append(a); a.click(); a.remove(); }

let act = null;
go.onclick = () => { act?.(); };
go.addEventListener('pointerdown', () => { U.go.boost.to = -.055; });
addEventListener('pointerup', () => { U.go.boost.to = 0; for (const s of [U.a, U.b]) s.boost.to = dragging && s === U.a ? .1 : 0; });
go.addEventListener('pointerenter', e => { if (e.pointerType === 'mouse') U.go.boost.v += .55; });
for (const s of [U.a, U.b]) s.el.addEventListener('pointerdown', () => { if (!(s === U.a && wheelA.locked)) s.boost.to = .05; });
function refresh() {
  const all = [...files.values()], ready = all.filter(f => f.s === 'ready'), run = all.filter(busy), done = all.filter(f => f.s === 'done');
  let label = tx('convert'); act = null;
  if (mode === 'home') { label = tx('choose'); act = () => picker.click(); }
  else if (run.length && !ready.length) { label = tx('stop'); act = () => run.forEach(remove); }
  else if (ready.length) { if (ready.length > 1) label = tx('convertN', ready.length); act = () => convert(ready); }
  else if (done.length) { label = tx(done.length > 1 ? 'dlAll' : 'dl'); act = () => { U.go.boost.v += 1.6; save(done.length > 1 ? `/api/zip?ids=${done.map(f => f.job)}` : `/api/jobs/${done[0].job}/download`); }; }
  go.disabled = !act; U.go.tint = act ? 1 : .55; swap(go.firstElementChild, label); paintIsland();
}

/* ============================================================ kalite */
const pill = seg.querySelector('.pill');
function movePill(jump) {
  if (mode === 'home') return;
  const b = seg.querySelector('[aria-checked=true]'), x = b.offsetLeft, from = pill.x ?? x;
  pill.x = x; pill.style.width = `${b.offsetWidth}px`; pill.style.transform = `translateX(${x}px)`;
  if (!jump && Math.abs(from - x) > 1) {
    anim(pill, [{ transform: `translateX(${from}px)` }, { transform: `translateX(${x}px)` }], quick);
    anim(pill, [{ scale: '1 1' }, { scale: '1.28 .84', offset: .25 }, { scale: '1 1' }], { duration: 420, easing: 'ease-out' });
  }
}
function setQuality(b) {
  if (b.dataset.q === quality) return; quality = b.dataset.q;
  for (const o of seg.querySelectorAll('button')) { o.setAttribute('aria-checked', o === b); o.tabIndex = o === b ? 0 : -1; }
  movePill(); for (const f of files.values()) if (f.s === 'done') { f.s = 'ready'; paint(f); } refresh();
}
seg.onclick = e => { const b = e.target.closest('button'); if (b) setQuality(b); };
seg.onkeydown = e => { const d = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]; if (!d) return; e.preventDefault(); const bs = [...seg.querySelectorAll('button')], b = bs[(bs.findIndex(o => o.dataset.q === quality) + d + 3) % 3]; setQuality(b); b.focus(); };
seg.querySelectorAll('button').forEach((b, i) => { b.tabIndex = i ? -1 : 0; });

/* ============================================================ hedef seçimi */
function pick(t, only) {
  if (only) { only.target = t; if (only.s !== 'ready') { only.s = 'ready'; only.error = ''; } paint(only); return refresh(); }
  target[kind] = t; chosen.set(kind, t); fill.slosh.v += 4;
  for (const f of files.values()) if (f.kind === kind && f.srv && !busy(f) && allows(f, t) && f.target !== t) { f.target = t; f.s = 'ready'; f.error = ''; paint(f); }
  refresh();
}
const pop = $('#pop'), scrim = $('#scrim');
$('#all').onclick = e => { demoUntil = Infinity; openPop(e.currentTarget); };
function openPop(from, f) {
  if (pop.open || !F) return;
  const cur = f ? f.target : wheelB.value, ok = f ? null : new Set(formatsOf(kind));
  const groups = f ? f.info.groups : F[kind].groups.map(g => ({ ...g, formats: g.formats.filter(x => ok.has(x)) })).filter(g => g.formats.length);
  const known = new Set(groups.flatMap(g => g.formats)), rest = ok ? [...ok].filter(x => !known.has(x)) : [];
  if (rest.length) groups.push({ kind: 'other', formats: rest });
  pop.innerHTML = groups.map(g => `<h3>${group(g.kind)}</h3><div>${g.formats.map(x => `<button type="button" class="tap" data-f="${x}" aria-pressed="${x === cur}">${x.toUpperCase()}</button>`).join('')}</div>`).join('');
  pop.open = true; pop.from = from; pop.hidden = scrim.hidden = false; pop.scrollTop = 0;
  const b = from.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight, m = 10, cx = b.left + b.width / 2, cy = b.top + b.height / 2;
  const left = clamp(cx - w / 2, m, innerWidth - w - m), top = clamp(cy - h / 2, m, innerHeight - h - m);
  Object.assign(pop.style, { left: `${left}px`, top: `${top}px`, transformOrigin: `${cx - left}px ${cy - top}px` });
  pop.anim?.cancel();
  pop.anim = anim(pop, [{ opacity: 0, transform: 'scale(.12)', borderRadius: '120px' }, { opacity: 1, offset: .16 }, { opacity: 1, transform: 'none', borderRadius: '34px' }], bounce);
  pop.querySelectorAll('button').forEach((o, i) => anim(o, [{ opacity: 0, transform: 'scale(.4)' }, { opacity: 1, transform: 'none' }], { ...bounce, delay: 40 + i * 9 }));
  pop.onclick = e => {
    const t = e.target.closest('[data-f]'); if (!t) return;
    pop.querySelectorAll('[data-f]').forEach(o => o.setAttribute('aria-pressed', o === t));
    if (f) pick(t.dataset.f, f); else { pick(t.dataset.f); wheelB.show(t.dataset.f, 1); }
    setTimeout(closePop, motion.on ? 130 : 0);
  };
  (pop.querySelector('[aria-pressed=true]') || pop.querySelector('button')).focus({ preventScroll: true, focusVisible: false });
}
function closePop(now) {
  if (!pop.open) return; pop.open = false; scrim.hidden = true;
  if (pop.contains(document.activeElement)) (pop.from.closest?.('.tile')?.querySelector('.wheel') || pop.from).focus({ preventScroll: true, focusVisible: false });
  const cs = getComputedStyle(pop), from = { opacity: cs.opacity, transform: cs.transform }; pop.anim?.cancel();
  if (now === true) { pop.hidden = true; return; }
  const a = pop.anim = anim(pop, [from, { opacity: 0, transform: 'scale(.14)', filter: 'blur(6px)' }], { duration: 230, easing: 'cubic-bezier(.5,0,.8,.4)', fill: 'forwards' });
  a.finished.then(() => { if (!pop.open) { pop.hidden = true; a.cancel(); } }, () => { });
}
scrim.onpointerdown = closePop;
addEventListener('keydown', e => {
  if (e.key === 'Escape') closePop();
  if (e.key === 'Tab' && pop.open) { const b = [...pop.querySelectorAll('button')], i = b.indexOf(document.activeElement); if (e.shiftKey ? i <= 0 : i === b.length - 1) { e.preventDefault(); b.at(e.shiftKey ? -1 : 0).focus(); } }
});

/* ============================================================ başlangıç */
const mBtn = $('#motion');
const paintMotion = () => { mBtn.setAttribute('aria-pressed', motion.on); mBtn.lastElementChild.textContent = tx(motion.on ? 'motionOn' : 'motionOff'); mBtn.setAttribute('aria-label', tx('motion')); };
mBtn.onclick = () => { motion.set(!motion.on); paintMotion(); };
addEventListener('click', e => { if (!e.target.closest('button, .wheel, .surf, #pop')) stage.ripple(e.clientX, e.clientY, .7); });
addEventListener('beforeunload', e => { if ([...files.values()].some(busy)) e.preventDefault(); });
addEventListener('pagehide', () => { for (const f of files.values()) if (busy(f) && f.job) fetch(`/api/jobs/${f.job}`, { method: 'DELETE', keepalive: true, headers: { 'X-Convert': '1' } }); });
$('#lang').onclick = () => {
  const old = new Map([...document.querySelectorAll('[data-t]')].map(e => [e, e.textContent]));
  setLang(lang.now === 'en' ? 'tr' : 'en'); isl.key = isl.key === 'idle' ? 'idle' : '';
  for (const [e, was] of old) if (e.textContent !== was) anim(e, [{ opacity: 0, transform: 'translateY(9px)', filter: 'blur(4px)' }, { opacity: 1, transform: 'none', filter: 'blur(0)' }], quick);
  paintMotion(); for (const f of files.values()) paint(f); refresh(); stage.ripple(52, 32, .8);
};
applyStatic(); paintMotion(); root.style.setProperty('--hot', `rgb(${TONES.video[2].map(v => Math.round(v * 255))})`);
paintTabs(); layout(); refresh();
if (motion.on) {        // açılış: her şey ortadaki tek damladan ayrılır
  const cx = innerWidth / 2, cy = U.a.y.to;
  for (const [s, d] of [[U.a, 0], [U.b, 0], [U.link, 0], [U.go, 170], [U.tabs, 300]]) {
    const y = s === U.tabs || s === U.go ? innerHeight + 90 : cy, to = { x: s.x.to, y: s.y.to, w: s.w.to, h: s.h.to };
    s.x.snap(cx); s.y.snap(y); if (s === U.a || s === U.b || s === U.link) { s.w.snap(20); s.h.snap(20); }
    setTimeout(() => { if (mode === 'home') { s.x.to = to.x; s.y.to = to.y; s.w.to = to.w; s.h.to = to.h; } }, 120 + d);
  }
  setTimeout(() => stage.ripple(cx, cy, .9), 140);
}
requestAnimationFrame(frame);
api('/api/formats').then(r => { F = r; for (const k of KINDS) for (const e of F[k].in) GUESS[e] ??= k; Object.assign(GUESS, { jpeg: 'image', tif: 'image', heif: 'image', htm: 'document', yml: 'data', mpeg: 'video', tgz: 'archive' }); syncWheels(); })
  .catch(() => island('err', tx('offlineShort'), 230, 44));
