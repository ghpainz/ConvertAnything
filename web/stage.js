// Sahne: 1) akan kıvrımlı duvar kâğıdı dokuya çizilir, 2) cam yüzeyler o dokuyu kırarak üstüne biner.
import { motion } from './motion.js';

export const MAX = 8, DROPS = 7;
const HEAD = `#version 300 es
precision highp float;
out vec4 o; uniform vec2 uRes; uniform float uT;`;

const WALL = `${HEAD}
uniform vec3 uA[4], uB[4]; uniform vec3 uWipe; uniform vec4 uR[4]; uniform vec2 uM; uniform float uStir;
mat2 rot(float a){ float c = cos(a), s = sin(a); return mat2(c, -s, s, c); }
vec3 silk(vec2 p, vec3 c[4]){
  float t = uT * .16;
  p = rot(.62) * p;
  p.x += .30*sin(p.y*1.7 + t*1.9) + .13*sin(p.y*3.7 - t*2.6 + p.x*1.5) + uStir*.10*sin(p.y*7. + t*14.);
  p.y += .24*sin(p.x*1.9 - t*1.5);
  p.x += .10*sin(p.y*2.6 + t*1.3 + p.x*2.);
  float h = p.x*1.55 + t*.42 + .22*sin(p.y*1.1 + t);
  float k = floor(h), s = h - k;                        // her kıvrım: yumuşak yükseliş, keskin kenar
  float e = fwidth(h) * 1.6;
  float lit = pow(s, 1.9);
  float sheen = .5 + .5*sin(p.y*2.2 + k*2.4 + t*2.);
  vec3 body = mix(c[0], c[1], smoothstep(0., .85, lit + .18*sheen));
  body = mix(body, c[2], smoothstep(.62, 1., s) * (.35 + .65*sheen) * .85);
  float odd = step(1.5, mod(k + 300., 3.));
  body = mix(body, mix(c[0], c[3], lit), odd * (.45 + .55*sheen) * .9);
  vec3 next = c[0] * .55;                               // bir sonraki kıvrımın gölgesi
  body = mix(next, body, smoothstep(0., .16, s) * .75 + .25);
  return mix(body, next, smoothstep(1. - e, 1., s));
}
void main(){
  vec2 px = gl_FragCoord.xy; px.y = uRes.y - px.y;
  vec2 d = vec2(0.); float glow = 0.;
  for (int i = 0; i < 4; i++) if (uR[i].w > 0.) {       // su halkaları
    vec2 v = px - uR[i].xy; float l = length(v) + .001, f = uR[i].z * 900.;
    float w = exp(-pow((l - f) / 95., 2.)) * exp(-uR[i].z * 1.9) * uR[i].w;
    d -= v / l * w * 62. * sin((l - f) * .035); glow += w;
  }
  vec2 m = px - uM; float ml = length(m); d += m / (ml + 1.) * 26. * exp(-ml*ml / 60000.);
  vec2 p = (px + d - .5*uRes) / uRes.y;
  float a = atan(px.y - uWipe.y, px.x - uWipe.x);
  float edge = length(px - uWipe.xy) - uWipe.z + 34.*sin(a*5. + uT*2.) + 18.*sin(a*9. - uT*3.);
  vec3 c = edge < 0. ? silk(p, uB) : silk(p, uA);
  c += (.55*exp(-abs(edge) / 26.) * step(1., uWipe.z)) * uB[2] + glow * .16;
  vec2 q = px / uRes - .5;
  o = vec4(c * (1. - .55*dot(q, q)), 1.);
}`;

const GLASS = `${HEAD}
uniform sampler2D uW; uniform float uDpr; uniform vec2 uL; uniform vec3 uTone;
uniform vec4 uS[${MAX}], uP[${MAX}], uF[${MAX}]; uniform vec3 uD[${DROPS}]; uniform vec4 uLens;
float smin(float a, float b, float k){ float h = max(k - abs(a - b), 0.) / k; return min(a, b) - h*h*h*k/6.; }
float rr(vec2 p, vec2 b, float r){                     // sürekli eğrilikli köşe (squircle)
  vec2 q = abs(p) - b + r, m = max(q, 0.);
  float n = r > .92*min(b.x, b.y) ? length(m) : pow(m.x*m.x*m.x + m.y*m.y*m.y + 1e-6, 1./3.);   // haplar tam yuvarlak
  return n + min(max(q.x, q.y), 0.) - r;
}
int G;                                                  // en yakın yüzeyin grubu
float scene(vec2 p){
  float g[5]; for (int i = 0; i < 5; i++) g[i] = 1e4;
  for (int i = 0; i < ${MAX}; i++) if (uS[i].z > 1.) {
    int k = int(uP[i].y); g[k] = smin(g[k], rr(p - uS[i].xy, uS[i].zw, uP[i].x), k == 0 ? 46. : 26.);
  }
  for (int i = 0; i < ${DROPS}; i++) if (uD[i].z > 1.) g[0] = smin(g[0], length(p - uD[i].xy) - uD[i].z, 60.);
  float d = 1e4; for (int i = 0; i < 5; i++) if (g[i] < d) { d = g[i]; G = i; }
  return d;
}
vec3 tap(vec2 p, float lod){
  vec2 e = vec2(exp2(lod) * .8) , u = 1. / uRes;
  if (lod < .6) return textureLod(uW, vec2(p.x, uRes.y - p.y) * u, lod).rgb;
  vec3 c = vec3(0.);
  c += textureLod(uW, vec2(p.x + e.x, uRes.y - p.y + e.y*.4) * u, lod).rgb;
  c += textureLod(uW, vec2(p.x - e.x, uRes.y - p.y - e.y*.4) * u, lod).rgb;
  c += textureLod(uW, vec2(p.x + e.x*.4, uRes.y - p.y - e.y) * u, lod).rgb;
  c += textureLod(uW, vec2(p.x - e.x*.4, uRes.y - p.y + e.y) * u, lod).rgb;
  return c * .25;
}
vec3 calm(vec3 c, float k){                             // yazı okunsun diye parlak bölgeleri kıs
  float l = dot(c, vec3(.3, .59, .11));
  return c * mix(1., k, smoothstep(.10, .62, l));
}
void main(){
  vec2 p = vec2(gl_FragCoord.x, uRes.y*uDpr - gl_FragCoord.y) / uDpr;
  vec3 col = tap(p, 0.);
  float d = scene(p); int mine = G;
  if (d < 60.) {
    vec2 e = vec2(1., 0.);
    vec2 g = vec2(scene(p+e) - scene(p-e), scene(p+e.yx) - scene(p-e.yx)); g /= max(length(g), 1e-4);
    col *= 1. - .42*exp(-max(d + g.y*-9., 0.) / 17.) * step(0., d);
    if (d < 1.) {
      vec4 P = vec4(0.), F = vec4(0.); float sum = 0., liquid = 0., crest = 0.;
      for (int i = 0; i < ${MAX}; i++) if (uS[i].z > 1. && int(uP[i].y) == mine) {   // komşu yüzeylerin özellikleri de birbirine karışır
        vec2 q = p - uS[i].xy; float w = exp(-max(rr(q, uS[i].zw, uP[i].x), -26.) / 13.);
        P += w*uP[i]; F += w*uF[i]; sum += w;
        if (uF[i].x >= 0.) {
          float top = uS[i].w * (1. - 2.*uF[i].x) + (4. + uF[i].w)*sin(q.x*.035 + uT*3.1) + (2.5 + uF[i].w*.5)*sin(q.x*.06 - uT*4.3);
          if (uF[i].x > .995) top = -1e3;
          liquid += w * smoothstep(-1., 1., q.y - top) * step(.004, uF[i].x);
          crest  += w * exp(-pow((q.y - top - 2.) / 2.2, 2.)) * step(.004, uF[i].x);
        }
      }
      P /= sum; F /= sum; liquid /= sum; crest /= sum;
      float w = P.z, m = clamp(1. + d / w, 0., 1.), m3 = m*m*m;
      vec2 off = -g * m3 * w * 2.6;                          // kenarda güçlü kırılma
      float lod = mix(P.w, .3, m*m*.85);
      vec3 b = vec3(tap(p + off*.86, lod).r, tap(p + off, lod).g, tap(p + off*1.16, lod).b);
      b = calm(b, P.w > 4. ? .34 : .46) + .035;
      vec3 liq = uTone * (.72 + .28*m) + .10*sin(p.y*.05 + uT*2. + p.x*.03);
      b = mix(b, mix(liq, b*1.5 + uTone*.3, .22), liquid * .86);
      b += crest * .42;
      b = mix(b, vec3(.965, .975, 1.), F.y);          // belirgin (beyaz) cam
      float l = dot(g, uL);
      float line = smoothstep(2.4, .4, abs(-d - 1.3));
      b += line * (.16 + .84*pow(abs(l), 2.4) * (l > 0. ? 1. : .62)) * .85;
      b += m3*m * (.20 + .26*l) * (1. - .6*F.y);
      b -= .07 * exp(-pow((-d - w*.5) / (w*.3), 2.)) * (1. - liquid*.6) * (.4 - .6*l) * (1. - F.y);
      col = mix(col, b, clamp(.5 - d, 0., 1.));
    }
  }
  if (uLens.z > 2.) {                                    // sekme merceği: camın üstünde ikinci cam
    vec2 q = p - uLens.xy; float r = uLens.w, dl = rr(q, uLens.zw, r);
    if (dl < 1.) {
      vec2 g = normalize(vec2(rr(q+vec2(1,0), uLens.zw, r) - rr(q-vec2(1,0), uLens.zw, r), rr(q+vec2(0,1), uLens.zw, r) - rr(q-vec2(0,1), uLens.zw, r)) + 1e-5);
      float m = clamp(1. + dl / 17., 0., 1.);
      vec3 b = vec3(tap(p - g*m*m*44., 1.).r, tap(p - g*m*m*52., 1.).g, tap(p - g*m*m*60., 1.).b);
      b = calm(b, .62) * .85 + .15;
      float l = dot(g, uL);
      b += smoothstep(2.2, .3, abs(-dl - 1.1)) * (.25 + .75*pow(abs(l), 2.)) * .8 + m*m*m*.12;
      col = mix(col, b, clamp(.5 - dl, 0., 1.));
    }
  }
  float n = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
  o = vec4(col + (n - .5) / 160., 1.);
}`;

const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255);
export const TONES = Object.fromEntries(Object.entries({     // koyu, ana, parlak, karşıt
  video: ['#040a2c', '#0f3cff', '#59c8ff', '#ff6a2e'], audio: ['#23030f', '#e81f4c', '#ff9c66', '#7a1fd0'],
  image: ['#021d1a', '#009a78', '#8cf0b4', '#f2c230'], document: ['#03142a', '#0878c4', '#a4e6ff', '#e9eef5'],
  data: ['#07200a', '#3a9a1e', '#d3f25e', '#0aa79c'], subtitle: ['#251200', '#e07a00', '#ffdd84', '#e23a22'],
  archive: ['#101116', '#565c6e', '#d5dae6', '#ff7d2e'], font: ['#1d0320', '#b3149a', '#ff86cb', '#ff9d3f'],
}).map(([k, v]) => [k, v.map(hex)]));

export function createStage(canvas) {
  const st = { ok: false, t: 0, W: 0, H: 0, S: new Float32Array(MAX * 4), P: new Float32Array(MAX * 4), F: new Float32Array(MAX * 4),
    D: new Float32Array(DROPS * 3), lens: [0, 0, 0, 0], light: [-.5, -.86], mouse: [-999, -999], stir: 0, ripples: [] };
  const gl = canvas.getContext('webgl2', { antialias: false, alpha: false, powerPreference: 'high-performance' });
  let wall, glass, tex, fbo, dpr = 1, tw = 0, th = 0, cur = TONES.video, next = null, wipe = [0, 0, 0], wipeAt = 0;

  function program(src) {
    const p = gl.createProgram();
    for (const [t, s] of [[gl.VERTEX_SHADER, '#version 300 es\nin vec2 a; void main(){ gl_Position = vec4(a, 0., 1.); }'], [gl.FRAGMENT_SHADER, src]]) {
      const h = gl.createShader(t); gl.shaderSource(h, s); gl.compileShader(h);
      if (!gl.getShaderParameter(h, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(h));
      gl.attachShader(p, h);
    }
    gl.bindAttribLocation(p, 0, 'a'); gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    const u = {};
    for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i++) {
      const n = gl.getActiveUniform(p, i).name; u[n.replace('[0]', '')] = gl.getUniformLocation(p, n);
    }
    return { p, u };
  }
  function build() {
    wall = program(WALL); glass = program(GLASS);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    tex = gl.createTexture(); fbo = gl.createFramebuffer(); st.ok = true;
  }
  function resize() {
    st.W = innerWidth; st.H = innerHeight;
    if (!st.ok) return;
    dpr = Math.min(devicePixelRatio || 1, 2, Math.sqrt(4.5e6 / (st.W * st.H)));
    canvas.width = Math.round(st.W * dpr); canvas.height = Math.round(st.H * dpr);
    tw = Math.round(st.W * Math.min(1, dpr * .8)); th = Math.round(st.H * Math.min(1, dpr * .8));
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, tw, th, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.MIRRORED_REPEAT); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.MIRRORED_REPEAT);
    gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
  }
  try { if (gl) build(); } catch (e) { console.error(e); }
  document.documentElement.classList.toggle('no-gl', !st.ok);
  canvas.addEventListener('webglcontextlost', e => { e.preventDefault(); st.ok = false; });
  canvas.addEventListener('webglcontextrestored', () => { build(); resize(); });
  resize();
  st.resize = resize;
  st.ripple = (x, y, amp = 1) => { if (motion.on) { st.ripples.push([x, y, 0, amp]); if (st.ripples.length > 4) st.ripples.shift(); } };
  // Renk, tıklanan yerden sıvı gibi yayılarak değişir
  st.tone = (kind, x, y) => {
    const t = TONES[kind];
    if (t === (next || cur)) return;
    if (next && wipeAt > .25) cur = next;
    next = t; wipe = [x, y, 0]; wipeAt = 0;
    if (!motion.on) { cur = t; next = null; }
  };
  st.current = () => next || cur;
  st.draw = dt => {
    if (motion.on) st.t += dt;
    for (const r of st.ripples) r[2] += dt;
    st.ripples = st.ripples.filter(r => r[2] < 2.6);
    if (next) {
      wipeAt += dt / 1.15;
      const e = wipeAt < .5 ? 2 * wipeAt * wipeAt : 1 - (2 - 2 * wipeAt) ** 2 / 2;
      wipe[2] = 2 + e * (Math.hypot(Math.max(wipe[0], st.W - wipe[0]), Math.max(wipe[1], st.H - wipe[1])) + 70);
      if (wipeAt >= 1) { cur = next; next = null; wipe[2] = 0; }
    }
    if (!st.ok) return;
    const k = tw / st.W;
    gl.useProgram(wall.p); gl.bindFramebuffer(gl.FRAMEBUFFER, fbo); gl.viewport(0, 0, tw, th);
    // Duvar kâğıdı CSS pikselinde hesaplanır; ölçek dokunun çözünürlüğüne göre
    gl.uniform2f(wall.u.uRes, tw, th); gl.uniform1f(wall.u.uT, st.t);
    gl.uniform3fv(wall.u.uA, cur.flat()); gl.uniform3fv(wall.u.uB, (next || cur).flat());
    gl.uniform3f(wall.u.uWipe, wipe[0] * k, wipe[1] * k, next ? wipe[2] * k : -999);
    const r = new Float32Array(16); st.ripples.forEach((q, i) => r.set([q[0] * k, q[1] * k, q[2] * k, q[3]], i * 4));
    gl.uniform4fv(wall.u.uR, r); gl.uniform2f(wall.u.uM, st.mouse[0] * k, st.mouse[1] * k); gl.uniform1f(wall.u.uStir, st.stir);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.bindTexture(gl.TEXTURE_2D, tex); gl.generateMipmap(gl.TEXTURE_2D);
    gl.useProgram(glass.p); gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, canvas.width, canvas.height);
    const u = glass.u;
    gl.uniform2f(u.uRes, st.W, st.H); gl.uniform1f(u.uDpr, canvas.height / st.H); gl.uniform1f(u.uT, st.t);
    gl.uniform4fv(u.uS, st.S); gl.uniform4fv(u.uP, st.P); gl.uniform4fv(u.uF, st.F); gl.uniform3fv(u.uD, st.D);
    gl.uniform4fv(u.uLens, st.lens); gl.uniform2fv(u.uL, st.light); gl.uniform3fv(u.uTone, st.current()[1]);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  };
  return st;
}
