// Yay fiziği. Her hareket bir yaydır: yarıda kesilir, hızını korur, yeni hedefe akar.
const local = ['localhost', '127.0.0.1'].includes(location.hostname);
const saved = localStorage.getItem('ca-motion');
export const motion = {
  // Kendi bilgisayarında animasyonlar varsayılan açık; yayınlanırsa ziyaretçinin sistem tercihine uyar.
  on: saved ? saved === '1' : local || !matchMedia('(prefers-reduced-motion: reduce)').matches,
  set(v) { this.on = v; localStorage.setItem('ca-motion', v ? '1' : '0'); document.documentElement.classList.toggle('still', !v); },
};
document.documentElement.classList.toggle('still', !motion.on);

export class Spring {
  constructor(x, response = .5, damping = .8) { this.x = this.to = x; this.v = 0; this.tune(response, damping); }
  tune(response, damping) { this.k = (2 * Math.PI / response) ** 2; this.c = 4 * Math.PI * damping / response; return this; }
  snap(x) { this.x = this.to = x; this.v = 0; }
  step(dt) {
    if (!motion.on) { this.snap(this.to); return; }
    const n = Math.max(1, Math.ceil(dt / .004)), h = dt / n;    // 60 Hz ve 144 Hz'de aynı hareket
    for (let i = 0; i < n; i++) { this.v += (this.k * (this.to - this.x) - this.c * this.v) * h; this.x += this.v * h; }
    if (Math.abs(this.v) < .002 && Math.abs(this.to - this.x) < .0005) this.snap(this.to);
  }
}

// Aynı yayın CSS/WAAPI karşılığı
function curve(response, damping) {
  const w = 2 * Math.PI / response, z = damping, wd = w * Math.sqrt(1 - z * z), pts = [];
  const at = t => 1 - Math.exp(-z * w * t) * (Math.cos(wd * t) + (z * w / wd) * Math.sin(wd * t));
  const dur = Math.log(1000) / (z * w);
  for (let i = 0; i < 56; i++) pts.push(+at(dur * i / 56).toFixed(4));
  return { duration: dur * 1000, easing: `linear(${pts.join(',')},1)`, fill: 'backwards' };
}
export const smooth = curve(.55, .88), quick = curve(.34, .8), bounce = curve(.52, .58);
for (const [n, s] of Object.entries({ smooth, quick, bounce }))
  document.documentElement.style.setProperty(`--${n}`, `${Math.round(s.duration)}ms ${s.easing}`);

export function anim(el, frames, opts) { return el.animate(frames, motion.on ? opts : { duration: 1 }); }
export const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
export const mix = (a, b, t) => a + (b - a) * t;
