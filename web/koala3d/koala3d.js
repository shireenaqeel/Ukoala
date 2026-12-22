// <koala-3d>: the live 3D koala. Bundled into src/koa/static/koala3d/koala3d.js (see docs/koala3d.md).
// One WebGL canvas is shared by every <koala-3d> on the page and simply moves between them, so changing an
// outfit never reloads anything. Without WebGL 2, with data saver on, or after an error, the still picture stays.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { makeFur } from './fur.js';
import { makeStage } from './stage.js';

const HERE = new URL('.', import.meta.url), VERSION = new URL(import.meta.url).search;
const file = (name) => new URL(name + VERSION, HERE).href;
const IMG = [2400, 900], VIEW = 2 * 7.2 * Math.tan(Math.PI / 18);          // backdrop size, and how many metres tall it is
// spot: koala's place in metres. Lights: [colour, strength]. grass: blades drawn over the toes
const SCENES = {
  morning: { spot: 1.75, sky: ['#ffffff', '#c9cfa8', 1.75], key: ['#ffedd2', 1.55], from: [-3, 4.6, 3.2], rim: ['#fff0d0', 1.1], grass: ['#5f7f35', '#86a24c'] },
  afternoon: { spot: 1.75, sky: ['#ffffff', '#c9d2ae', 1.8], key: ['#fff8ea', 1.65], from: [-1.6, 5.4, 3.4], rim: ['#ffffff', .8], grass: ['#5f8236', '#86a64c'] },
  evening: { spot: 1.75, sky: ['#ffe9e2', '#a99a80', 1.35], key: ['#ffc89a', 1.5], from: [-4, 3.2, 3], rim: ['#ff9d62', 1.6], grass: ['#4a5a2a', '#6c7638'] },
  night: { spot: 1.75, sky: ['#a9b8ee', '#4a5470', 1.0], key: ['#ffd3a0', 1.0], from: [-2.4, 3.2, 4], rim: ['#8fa6ff', 1.7], grass: ['#1f3324', '#2f4a34'] },
  den: { spot: -2.235, sky: ['#fff1de', '#b08a66', 1.5], key: ['#ffe0b4', 1.6], from: [-1.2, 5, 3.6], rim: ['#ffb870', 1.1], grass: null },
};
const UKES = { uke_honey: null, uke_sky: ['#7fb2da', '#5e8fb8'], uke_coral: ['#e58a73', '#c96a55'], uke_mint: ['#8ccba8', '#68a887'], uke_midnight: ['#4b4f8a', '#33366a'], uke_gold: ['#f2c24c', '#c99a1e'] };
const QUALITY = [{ layers: 28, dpr: 2 }, { layers: 18, dpr: 1.6 }, { layers: 12, dpr: 1.15 }];
const calm = matchMedia('(prefers-reduced-motion: reduce)');

class Viewer {
  constructor() {
    const R = this.R = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'low-power' });
    R.toneMapping = THREE.NeutralToneMapping; R.shadowMap.enabled = true; R.shadowMap.type = THREE.VSMShadowMap;
    this.canvas = R.domElement; this.canvas.className = 'k3-canvas'; this.canvas.setAttribute('aria-hidden', 'true');
    const S = this.S = new THREE.Scene(); S.environment = new THREE.PMREMGenerator(R).fromScene(new RoomEnvironment(), .06).texture; S.environmentIntensity = .4;
    this.C = new THREE.PerspectiveCamera(20, IMG[0] / IMG[1], .5, 30); this.C.position.set(0, 1.25, 7.2);
    this.sky = new THREE.HemisphereLight(); this.key = new THREE.DirectionalLight(); this.rim = new THREE.DirectionalLight();
    const k = this.key; k.castShadow = true; k.shadow.mapSize.set(512, 512); k.shadow.radius = 9; k.shadow.blurSamples = 16; k.shadow.bias = -.004; k.shadow.normalBias = .05; k.shadow.intensity = .65; Object.assign(k.shadow.camera, { left: -1.3, right: 1.3, top: 1.3, bottom: -1.3, near: 1, far: 12 });
    this.stand = new THREE.Group(); this.turn = new THREE.Group(); this.stand.add(this.turn); S.add(this.sky, k, k.target, this.rim, this.rim.target, this.stand);
    this.level = matchMedia('(pointer: coarse)').matches ? 1 : 0; this.angle = 0; this.spin = 0; this.worn = {}; this.last = 0; this.times = [];
    this.canvas.addEventListener('webglcontextlost', () => { this.lost = true; this.host?.classList.remove('live'); });
    calm.addEventListener('change', () => this.wake());
    document.addEventListener('visibilitychange', () => this.wake());
    this.seen = new IntersectionObserver((e) => { this.visible = e.at(-1).isIntersecting; this.wake(); });
    this.sized = new ResizeObserver(() => { this.layout(); this.wake(); });
    this.dragging();
  }
  async load() {
    const L = new GLTFLoader(), [k, u] = await Promise.all(['koala.glb', 'ukulele.glb'].map((n) => L.loadAsync(file(n))));
    const body = new THREE.Group(); body.rotation.x = -Math.PI / 2; body.add(k.scene, u.scene); this.turn.add(body); this.body = body; body.updateMatrixWorld(true);
    let base; k.scene.traverse((m) => { if (!m.isMesh) return; m.frustumCulled = false; if (m.geometry.attributes._comb) base = m; else { m.receiveShadow = m.material.name === 'nose'; if (m.material.name === 'nose') { m.material.color.setScalar(.8); m.material.envMapIntensity = .5; } if (m.material.name === 'eye') m.material.envMapIntensity = .8; } if (m.material.map) m.material.map.anisotropy = 4; });
    k.scene.getObjectByName('chest').attach(u.scene); this.head = k.scene.getObjectByName('head'); this.headRest = this.head.matrixWorld.clone().invert().multiply(body.matrixWorld); this.fits = {};
    this.uke = {}; u.scene.traverse((m) => { if (m.isMesh) { m.castShadow = m.receiveShadow = true; if (/uke_(side|top)/.test(m.material.name)) { m.material = m.material.clone(); this.uke[m.material.name] = { m: m.material, map: m.material.map }; } } });
    this.fur = makeFur(base); base.parent.add(this.fur.mesh);
    // A slightly slimmer copy casts the shadows, so the skin never shadows itself.
    const p = base.geometry.attributes.position.clone(), n = base.geometry.attributes.normal; for (let i = 0; i < p.count; i++) p.setXYZ(i, p.getX(i) - n.getX(i) * .03, p.getY(i) - n.getY(i) * .03, p.getZ(i) - n.getZ(i) * .03);
    base.geometry = base.geometry.clone(); base.geometry.setAttribute('position', p); base.castShadow = true; base.material = new THREE.MeshBasicMaterial({ colorWrite: false, depthWrite: false });
    const c = document.createElement('canvas'); c.width = c.height = 128; const x = c.getContext('2d');
    for (const [cx, r, a] of [[64, 63, .42], [42, 23, .55], [86, 23, .55]]) { x.save(); x.translate(cx, 64); x.scale(1, .62); const g = x.createRadialGradient(0, 0, 0, 0, 0, r); g.addColorStop(0, `rgba(30,24,16,${a})`); g.addColorStop(.55, `rgba(30,24,16,${a * .45})`); g.addColorStop(1, 'rgba(30,24,16,0)'); x.fillStyle = g; x.fillRect(-64, -105, 128, 210); x.restore(); }
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; const sh = new THREE.Mesh(new THREE.PlaneGeometry(1.8, 1.55), new THREE.MeshBasicMaterial({ map: t, transparent: true, depthWrite: false })); sh.rotation.x = -Math.PI / 2; sh.position.set(0, .004, .06); this.stand.add(sh);
    this.blades(); this.mix = new THREE.AnimationMixer(k.scene); this.acts = {}; for (const a of k.animations) this.acts[a.name] = this.mix.clipAction(a);
    this.mix.addEventListener('finished', () => this.play('idle')); this.play('idle', 0); this.mix.update(0); this.quality(this.level);
  }
  // Hats and glasses are a separate download, fetched the first time one is worn or the Den opens.
  outfits() {
    return this.fitting ??= new GLTFLoader().loadAsync(file('outfits.glb')).then((o) => {
      const rest = new THREE.Group(); rest.matrixAutoUpdate = false; rest.matrix.copy(this.headRest); this.head.add(rest);
      for (const f of [...o.scene.children]) { rest.add(f); f.visible = false; this.fits[f.name] = f; f.traverse((m) => { if (m.isMesh) { m.castShadow = !/lens/.test(m.material.name); m.receiveShadow = true; } }); }
    }).catch(() => { this.fitting = null; });
  }
  blades() {
    const n = 170, v = [], c = []; let s = 7; const r = () => (s = (s * 16807) % 2147483647) / 2147483647;
    for (let i = 0; i < n; i++) { const x = (r() - .5) * 1.5, z = .16 + r() * .32, h = .045 + r() * .07, w = .006 + r() * .004, l = (r() - .5) * .06; v.push(x - w, -.01, z, x + w, -.01, z, x + l, h, z + .01); const k = r(); c.push(k * .5, 0, 0, k * .5, 0, 0, .5 + k * .5, 0, 0); }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(v, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(c, 3));
    const m = new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide, toneMapped: false }); this.gA = { value: new THREE.Color() }; this.gB = { value: new THREE.Color() };
    m.onBeforeCompile = (p) => { p.uniforms.gA = this.gA; p.uniforms.gB = this.gB; p.fragmentShader = p.fragmentShader.replace('#include <common>', '#include <common>\nuniform vec3 gA, gB;').replace('#include <color_fragment>', 'diffuseColor.rgb = mix(gA, gB, vColor.r);'); };
    this.grass = new THREE.Mesh(g, m); this.stand.add(this.grass);
  }
  quality(i) { this.level = i; this.fur.setLayers(QUALITY[i].layers); this.times = []; this.layout(); }
  async scene(name) {
    if (this.sceneName === name) return; const c = SCENES[name] ?? SCENES.morning; this.sceneName = name;
    const bg = await new THREE.TextureLoader().loadAsync(file(`${name}.webp`)); bg.colorSpace = THREE.SRGBColorSpace; bg.generateMipmaps = false; bg.minFilter = THREE.LinearFilter; this.S.background?.dispose?.(); this.S.background = bg; this.conf = c;
    this.sky.color.set(c.sky[0]); this.sky.groundColor.set(c.sky[1]); this.sky.intensity = c.sky[2]; this.key.color.set(c.key[0]); this.key.intensity = c.key[1]; this.rim.color.set(c.rim[0]); this.rim.intensity = c.rim[1];
    this.key.position.set(c.spot + c.from[0] * .7, c.from[1], c.from[2]); this.key.target.position.set(c.spot, .9, 0); this.rim.position.set(c.spot - 2.4, 2.8, -3); this.rim.target.position.set(c.spot, 1, 0);
    this.stand.position.x = c.spot; this.stand.rotation.y = -Math.atan2(c.spot, 7.2); this.stand.scale.setScalar(.84);
    if ((this.grass.visible = !!c.grass)) { this.gA.value.set(c.grass[0]); this.gB.value.set(c.grass[1]); }
    this.S.environmentIntensity = name === 'night' ? .2 : .4;
  }
  dress({ hat, glasses, uke }) {
    for (const [n, f] of Object.entries(this.fits)) f.visible = n === hat || n === glasses;
    const p = UKES[uke]; for (const [n, k] of Object.entries(this.uke)) { k.m.map = p ? null : k.map; k.m.color.set(p ? p[n === 'uke_top' ? 0 : 1] : '#ffffff'); k.m.metalness = uke === 'uke_gold' ? .75 : 0; k.m.roughness = uke === 'uke_gold' ? .28 : .36; k.m.needsUpdate = true; }
    this.now = { hat, glasses, uke };
  }
  play(name, fade = .3) {
    const a = this.acts?.[name]; if (!a || a === this.cur) return; a.reset(); const once = name === 'cheer' || name === 'tryagain';
    a.setLoop(once ? THREE.LoopOnce : THREE.LoopRepeat); a.clampWhenFinished = true; a.setEffectiveWeight(1).play(); if (this.cur) this.cur.crossFadeTo(a, fade, false); this.cur = a; clearTimeout(this.timer);
    if (name === 'strum') this.timer = setTimeout(() => this.play('idle', .5), 6000); this.wake();
  }
  // Line the 3D view up with the backdrop, cropped the way CSS "cover" would.
  layout() {
    const h = this.host; if (!h || !this.conf || !h.clientWidth) return; const W = h.clientWidth, H = h.clientHeight, s = Math.max(W / IMG[0], H / IMG[1]), iw = IMG[0] * s, ih = IMG[1] * s, fx = .5 + this.conf.spot / (VIEW * IMG[0] / IMG[1]);
    const at = +(W < 640 ? h.dataset.atPhone : h.dataset.at) || fx, x = Math.min(0, Math.max(W - iw, at * W - fx * iw)), y = Math.min(0, Math.max(H - ih, (H - ih) * .55));
    this.R.setPixelRatio(Math.min(devicePixelRatio || 1, QUALITY[this.level].dpr)); this.R.setSize(W, H, false);
    this.C.aspect = IMG[0] / IMG[1]; this.C.setViewOffset(iw, ih, -x, -y + .23 / VIEW * ih, W, H);
    const b = this.S.background; b.repeat.set(W / iw, H / ih); b.offset.set(-x / iw, 1 - (H - y) / ih); this.dirty = true;
  }
  async show(host) {
    this.host = host; const token = this.token = Symbol(); await Promise.all([this.scene(host.getAttribute('scene')), (host.hasAttribute('hat') || host.hasAttribute('glasses') || host.getAttribute('scene') === 'den') && this.outfits()]); if (this.token !== token || this.lost) return;
    const w = { hat: host.getAttribute('hat'), glasses: host.getAttribute('glasses'), uke: host.getAttribute('uke') }, was = this.now; this.dress(w); this.equipped = w;
    host.append(this.canvas); this.seen.disconnect(); this.seen.observe(host); this.sized.disconnect(); this.sized.observe(host); this.layout(); this.R.render(this.S, this.C); host.classList.add('live'); this.visible = true;
    if (was && Object.keys(w).some((k) => w[k] && w[k] !== was[k])) this.play('cheer'); this.wake();
  }
  preview(slot, id) { if (!this.now) return; const off = this.now[slot] === id && this.equipped[slot] !== id; this.dress({ ...this.now, [slot]: off ? this.equipped[slot] : id }); this.dirty = true; if (slot === 'uke') this.play('strum'); this.wake(); }
  dragging() {
    const c = this.canvas; let x0 = null, moved = 0; c.addEventListener('pointerdown', (e) => { x0 = e.clientX; moved = 0; c.setPointerCapture(e.pointerId); });
    c.addEventListener('pointermove', (e) => { if (x0 === null) return; const d = e.clientX - x0; x0 = e.clientX; moved += Math.abs(d); this.angle += d * .011; this.held = true; this.dirty = true; this.wake(); });
    const up = () => { if (x0 !== null && moved < 6) this.play('strum'); x0 = null; this.held = false; this.rested = performance.now(); this.wake(); }; c.addEventListener('pointerup', up); c.addEventListener('pointercancel', up);
  }
  wake() { if (!this.on && this.host && !this.lost) { this.on = true; this.last = 0; requestAnimationFrame((t) => this.frame(t)); } }
  frame(t) {
    this.on = false; if (!this.host?.isConnected || !this.visible || document.hidden || !this.mix) return;
    if (this.last && t - this.last < 12) { this.on = true; requestAnimationFrame((n) => this.frame(n)); return; }                 // 60 a second is plenty
    const ms = this.last ? t - this.last : 16; this.last = t; const still = calm.matches; if (!still) this.mix.update(Math.min(.1, ms / 1000));
    if (!this.held && this.host.hasAttribute('home') && t - (this.rested ?? 0) > 1800) this.angle *= .94;                            // Home: turn back to face you
    this.turn.rotation.y = this.angle; if (!still || this.dirty) { this.R.render(this.S, this.C); this.dirty = false; }
    this.times.push(ms); if (this.times.length > 70) { const m = this.times.slice(20).sort((a, b) => a - b)[25]; this.times = []; this.ms = m; if (m > 26 && this.level < QUALITY.length - 1) this.quality(this.level + 1); }
    if (!still || this.held) { this.on = true; requestAnimationFrame((n) => this.frame(n)); }
  }
}
let viewer, ready;
const able = () => { if (navigator.connection?.saveData || navigator.deviceMemory <= 1) return false; try { return !!document.createElement('canvas').getContext('webgl2'); } catch { return false; } };
const start = () => ready ??= (async () => { if (!able()) throw new Error('3D is off on this device'); viewer = new Viewer(); await viewer.load(); return viewer; })();
customElements.define('koala-3d', class extends HTMLElement {
  connectedCallback() { const go = () => start().then((v) => this.isConnected && v.show(this)).catch((e) => { console.info('Ukoala: showing the still koala.', e.message); this.classList.add('flat'); }); if (viewer?.mix) go(); else (window.requestIdleCallback ?? setTimeout)(go); }
});
window.ukoala3d = { play: (n) => viewer?.play(n), preview: (s, i) => viewer?.preview(s, i), get state() { return viewer && { ms: viewer.ms, level: viewer.level, clip: viewer.cur?.getClip().name, worn: viewer.now, scene: viewer.sceneName }; }, _v: () => viewer };
makeStage(Viewer, { file, calm, able });
