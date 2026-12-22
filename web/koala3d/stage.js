// Chord Drop in 3D: a wooden ukulele neck that rolls towards you, with a leaf for every strum and your koala
// playing beside it. chord_drop.js still does all timing, input and scoring, and draws the score, chord cards and
// messages on its own canvas above this one. If 3D is off or too slow, it draws the flat game instead.
import * as THREE from 'three';
const W = 560, H = 640, SPEED = 3, FAR = 12.5, NEAR = 1.9, LANE = { D: -.258, U: .358 }, MID = .05, WIDE = 1.26;      // lanes line up with LANE_X in chord_drop.js
const SCENES = {
  scene_meadow: { img: 'drop-meadow', sky: ['#ffffff', '#c9d2ae', 1.8], key: ['#fff8ea', 1.7], from: [-1.8, 4.4, 3], rim: ['#ffffff', .8], env: .45, grass: ['#5f8236', '#86a64c'] },
  scene_beach: { img: 'drop-beach', sky: ['#ffe6d8', '#d9b48c', 1.5], key: ['#ffd2a6', 1.6], from: [-2.6, 3.6, 2.6], rim: ['#ff9d62', 1.8], env: .4 },
  scene_campfire: { img: 'drop-campfire', sky: ['#9fb0e8', '#6a4a34', .9], key: ['#ffa55c', 2.0], from: [3, 2, 2.4], rim: ['#7f97ff', 1.0], env: .2, fire: true, grass: ['#2a3a22', '#4a4a2a'] },
  scene_stars: { img: 'drop-stars', sky: ['#a9b8ee', '#4a5470', 1.2], key: ['#ffe0b8', 1.2], from: [-2, 3.6, 3.4], rim: ['#8fa6ff', 1.8], env: .25, grass: ['#1f3324', '#2f4a34'] },
};
const M = new THREE.Matrix4(), Q = new THREE.Quaternion(), E = new THREE.Euler(), P = new THREE.Vector3(), Z = new THREE.Vector3(), C = new THREE.Color();
// Everything on the neck melts away in the distance.
const fading = (m) => { m.transparent = true; m.onBeforeCompile = (p) => { p.fragmentShader = p.fragmentShader.replace('#include <color_fragment>', '#include <color_fragment>\ndiffuseColor.a *= 1. - smoothstep(9., 15., vViewPosition.z);'); }; return m; };

export const makeStage = (Viewer, { file, calm, able }) => {
  class Stage extends Viewer {
    constructor() { super(); this.C = new THREE.PerspectiveCamera(45, W / H, .1, 60); this.C.position.set(0, 2, 3.61); this.C.rotation.x = -13.1 * Math.PI / 180; this.canvas.className = 'drop-stage'; this.drawn = 0; this.signs = new Map(); this.neck(); }
    pool(geo, mat, n, order) { const m = new THREE.InstancedMesh(geo, mat, n); m.frustumCulled = false; m.renderOrder = order; m.count = 0; this.board.add(m); return m; }
    neck() {
      const b = this.board = new THREE.Group(), len = FAR + NEAR, std = (o) => fading(new THREE.MeshStandardMaterial(o)); this.S.add(b);
      const wood = this.wood = new THREE.TextureLoader().load(file('wood.webp')); wood.colorSpace = THREE.SRGBColorSpace; wood.wrapS = wood.wrapT = THREE.RepeatWrapping; wood.anisotropy = 8;
      const box = (w, h, x, y, m, o) => { const g = new THREE.BoxGeometry(w, h, len, 1, 1, 24), p = g.attributes.position, uv = g.attributes.uv; for (let i = 0; i < p.count; i++) uv.setXY(i, -p.getZ(i) / 2.6, p.getX(i) * .55 + .5); const k = new THREE.Mesh(g, m); k.position.set(MID + x, y, NEAR - len / 2); k.renderOrder = o; b.add(k); return k; };
      box(WIDE, .16, 0, -.08, std({ map: wood, color: '#b98f78', roughness: .5 }), 0);
      const edge = std({ color: '#f3e6cb', roughness: .4 }); box(.026, .17, -WIDE / 2, -.078, edge, 1); box(.026, .17, WIDE / 2, -.078, edge, 1);
      this.strings = [-.45, -.15, .15, .45].map((x, i) => { const s = new THREE.Mesh(new THREE.CylinderGeometry(1, 1, len, 6).rotateX(Math.PI / 2), std({ color: '#fbf6ea', roughness: .25 })); s.scale.set([.007, .010, .009, .007][i], .008, 1); s.position.set(MID + x, .035, NEAR - len / 2); s.renderOrder = 4; b.add(s); return s; });
      const wire = new THREE.CylinderGeometry(.013, .013, WIDE - .03, 8).rotateZ(Math.PI / 2);
      this.frets = this.pool(wire, std({ color: '#d9d3c6', metalness: .9, roughness: .3 }), 60, 3); this.pearls = this.pool(new THREE.CircleGeometry(.045, 24).rotateX(-Math.PI / 2), std({ color: '#fffaf0', roughness: .2 }), 20, 2);
      const leaf = new THREE.Shape(); leaf.moveTo(-.215, -.01); leaf.bezierCurveTo(-.13, .14, .09, .15, .225, .02); leaf.bezierCurveTo(.10, -.13, -.12, -.14, -.215, -.01);
      const g = new THREE.ExtrudeGeometry(leaf, { depth: .012, bevelThickness: .014, bevelSize: .014, bevelSegments: 4, curveSegments: 20 });
      const vein = new THREE.Shape(); vein.moveTo(-.27, -.025); vein.quadraticCurveTo(0, .015, .22, .021); vein.quadraticCurveTo(0, -.004, -.27, -.041);
      this.leaves = this.pool(g, std({ roughness: .38 }), 64, 7); this.veins = this.pool(new THREE.ShapeGeometry(vein, 12).translate(0, 0, .028), std({ roughness: .5 }), 64, 8);
      const arrow = new THREE.Shape([[0, -.085], [.066, -.012], [.024, -.012], [.024, .08], [-.024, .08], [-.024, -.012], [-.066, -.012]].map((p) => new THREE.Vector2(...p)));
      this.arrows = this.pool(new THREE.ShapeGeometry(arrow).translate(0, 0, .034), fading(new THREE.MeshLambertMaterial({ color: '#fff', emissive: '#fff', emissiveIntensity: .6, side: THREE.DoubleSide })), 64, 9);
      this.halos = this.pool(new THREE.TorusGeometry(.2, .012, 8, 40).scale(1.28, .9, 1), std({ color: '#ffe9ad', emissive: '#e8b23c', emissiveIntensity: .7, roughness: .3 }), 64, 7);
      this.shades = this.pool(new THREE.CircleGeometry(.2, 24).scale(1.15, .6, 1).rotateX(-Math.PI / 2), fading(new THREE.MeshLambertMaterial({ color: '#000', opacity: .32, depthWrite: false })), 64, 5);
      const nut = new THREE.Mesh(new THREE.CapsuleGeometry(.03, WIDE - .02, 6, 12).rotateZ(Math.PI / 2), new THREE.MeshStandardMaterial({ color: '#fff4dc', roughness: .3 })); nut.position.set(MID, .012, 0); nut.renderOrder = 5; b.add(nut);
      this.rings = {}; for (const l of ['D', 'U']) { const r = new THREE.Mesh(new THREE.TorusGeometry(.215, .016, 10, 48).scale(1.12, .78, 1).rotateX(-Math.PI / 2 + .5), new THREE.MeshStandardMaterial({ color: '#fff8e8', emissive: '#ffcf70', emissiveIntensity: .25, roughness: .3 })); r.position.set(LANE[l], .1, 0); r.renderOrder = 6; b.add(r); this.rings[l] = r; }
      const band = new THREE.PlaneGeometry(1, 1).rotateX(-Math.PI / 2).translate(0, 0, -.5); this.bands = Array.from({ length: 12 }, () => { const m = new THREE.Mesh(band, fading(new THREE.MeshLambertMaterial({ depthWrite: false, opacity: .4 }))), e = new THREE.Mesh(new THREE.BoxGeometry(WIDE, .022, .045), std({ roughness: .4 })), s = new THREE.Sprite(new THREE.SpriteMaterial({ depthWrite: false, toneMapped: false })); m.renderOrder = 1; e.renderOrder = 3; s.renderOrder = 10; s.scale.set(.42, .21, 1); b.add(m, e, s); return { m, e, s }; });
    }
    sign(text, color, mark) {
      const key = text + color + mark; if (this.signs.has(key)) return this.signs.get(key);
      const c = document.createElement('canvas'); c.width = 256; c.height = 128; const x = c.getContext('2d'); x.fillStyle = color; x.strokeStyle = '#fff8e8'; x.lineWidth = 8; x.beginPath(); x.roundRect(8, 8, 240, 112, 34); x.fill(); x.stroke(); x.fillStyle = '#fff'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.font = '800 72px Nunito, sans-serif'; x.fillText(text + (mark ? ' ' + mark : ''), 128, 68, 216);
      const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; this.signs.set(key, t); return t;
    }
    async scene(name) {
      const c = SCENES[name] ?? SCENES.scene_meadow; if (this.conf === c) return;
      const bg = await new THREE.TextureLoader().loadAsync(file(c.img + '.webp')); bg.colorSpace = THREE.SRGBColorSpace; bg.generateMipmaps = false; bg.minFilter = THREE.LinearFilter; this.S.background?.dispose?.(); this.S.background = bg; this.conf = c;
      this.sky.color.set(c.sky[0]); this.sky.groundColor.set(c.sky[1]); this.sky.intensity = c.sky[2]; this.key.color.set(c.key[0]); this.key.intensity = c.key[1]; this.rim.color.set(c.rim[0]); this.rim.intensity = c.rim[1]; this.S.environmentIntensity = c.env;
      const x = -1.1; this.stand.position.set(x, -.2, .02); this.stand.scale.setScalar(.44); this.stand.rotation.y = .2; this.key.position.set(x + c.from[0], c.from[1], c.from[2]); this.key.target.position.set(x, .3, 0); this.rim.position.set(x - 1.4, 2, -2.4); this.rim.target.position.set(x, .4, 0);
      if ((this.grass.visible = !!c.grass)) { this.gA.value.set(c.grass[0]); this.gB.value.set(c.grass[1]); }
    }
    async attach(canvas, cfg) {
      const token = this.token = Symbol(), skin = cfg.skin ?? {}, fit = skin.outfit ?? {}; await Promise.all([this.scene(skin.scene), (fit.hat || fit.glasses) && this.outfits()]); if (this.token !== token || this.lost) return false;
      this.dress(fit); this.host = canvas; canvas.before(this.canvas); this.sized.disconnect(); this.sized.observe(canvas); this.layout(); return true;
    }
    layout() { const h = this.host; if (!h?.clientWidth) return; this.canvas.style.width = h.clientWidth + 'px'; this.canvas.style.height = h.clientHeight + 'px'; this.R.setPixelRatio(Math.min(devicePixelRatio || 1, [2, 1.5, 1][this.level])); this.R.setSize(h.clientWidth, h.clientHeight, false); if (this.view) this.render(this.view); }
    put(m, i, x, y, z, rx = 0, rz = 0, s = 1) { m.setMatrixAt(i, M.compose(P.set(x, y, z), Q.setFromEuler(E.set(rx, 0, rz, 'XYZ')), Z.setScalar(s))); }
    // view: { now, chart, resolved, grades, checks, colour(chord), bounce, flash, running }
    render(v) {
      const { now, chart } = v, t = performance.now(), dt = Math.min(.1, (t - this.drawn) / 1000), at = (s) => (now - s) * SPEED; this.view = v; this.mix.update(dt);
      this.wood.offset.x = (now * SPEED / 2.6) % 1;
      let n = 0, k = 0; for (let b = Math.max(0, Math.floor((now - NEAR / SPEED) / chart.beat)); n < 60; b++) { const z = at(b * chart.beat); if (z < -FAR) break; if (z > NEAR) continue; const bar = b % chart.beats_per_bar === 0; M.makeScale(1, bar ? 1.5 : 1, bar ? 1.8 : 1).setPosition(MID, .004, z); this.frets.setMatrixAt(n++, M); if (b % chart.beats_per_bar === 1 && k < 20) this.put(this.pearls, k++, MID, .004, at((b + .5) * chart.beat)); }
      this.frets.count = n; this.pearls.count = k;
      let j = 0; chart.segments.forEach((s, i) => { const z0 = Math.min(NEAR, at(s.start)), z1 = Math.max(-FAR, at(s.end)); if (z1 >= NEAR || z0 <= -FAR || j >= this.bands.length) return; const b = this.bands[j++], col = v.colour(s.chord), z = at(s.start), ck = v.checks?.[i]; b.m.visible = true; b.m.material.color.set(col); b.m.position.set(MID, .004, z0); b.m.scale.set(WIDE - .03, 1, z0 - z1);
        b.e.visible = z < NEAR; b.e.material.color.set(col); b.e.position.set(MID, .012, z); const near = 1 - Math.max(0, Math.min(1, (z - .15) / .6)); b.s.visible = z < .75 && z > -FAR; b.s.position.set(MID - WIDE / 2 - .06, .2, z); b.s.material.map = this.sign(s.chord, col, ck ? (ck.ok ? '✓' : '✗') : ''); b.s.material.opacity = near * Math.max(0, Math.min(1, (z + FAR) / 3)); });
      for (; j < this.bands.length; j++) for (const o of Object.values(this.bands[j])) o.visible = false;
      let c = 0, h = 0; for (let i = 0; i < chart.notes.length && c < 64; i++) { const a = chart.notes[i], z = at(a.t); if (z < -FAR) break; if (z > 1.4) continue; const miss = v.grades?.[i] === 'miss'; if (v.resolved?.[i] && !miss) continue;
        const x = LANE[a.dir], y = miss ? .05 : .13 + .012 * Math.sin(t / 260 + i), rx = -.75, rz = a.dir === 'D' ? .3 : -.3; this.put(this.leaves, c, x, y, z, rx, rz); this.put(this.veins, c, x, y, z, rx, rz); this.put(this.arrows, c, x, y, z, rx, a.dir === 'D' ? 0 : Math.PI); this.put(this.shades, c, x, .008, z + .02);
        C.set(v.colour(a.chord)); if (miss) C.lerp(Z2, .7); this.leaves.setColorAt(c, C); this.veins.setColorAt(c, C.lerp(WHITE, .45)); if (a.change && i > 0 && !miss) this.put(this.halos, h++, x, y, z, rx, 0); c++; }
      for (const m of [this.leaves, this.veins, this.arrows, this.shades]) m.count = c; this.halos.count = h; for (const m of [this.frets, this.pearls, this.leaves, this.veins, this.arrows, this.shades, this.halos]) { m.instanceMatrix.needsUpdate = true; if (m.instanceColor) m.instanceColor.needsUpdate = true; }
      const f = v.flash?.life > 0 ? v.flash : null; for (const l of ['D', 'U']) { const p = f?.lane === l ? f.life * 2 : 0, r = this.rings[l]; r.scale.setScalar(1 + .16 * p); r.material.emissive.set(p ? { perfect: '#7be08f', good: '#ffc23c', miss: '#ff5a44' }[f.grade] : '#ffcf70'); r.material.emissiveIntensity = .25 + 1.6 * p; }
      this.strings.forEach((s, i) => { const p = f && f.grade !== 'miss' && (f.lane === 'D') === (i < 2) ? f.life : 0; s.position.y = .035 + .022 * p * Math.sin(t / 7 + i); });
      this.stand.position.y = -.2 + .05 * (v.bounce || 0); if (this.conf.fire) this.key.intensity = this.conf.key[1] * (.9 + .1 * Math.sin(t / 90) + .08 * Math.sin(t / 37));
      this.R.render(this.S, this.C); this.pace(v.running ? t - this.drawn : 0); this.drawn = t;
    }
    // Slow device: fewer hairs, then fewer pixels, then no koala, then the flat game.
    pace(ms) {
      if (!ms || ms > 400) { this.times = []; return; } this.times.push(ms); if (this.times.length < 60) return; const m = this.times.slice(10).sort((a, b) => a - b)[25]; this.times = []; this.ms = m;
      if (m <= 27) return; if (this.level < 2) this.quality(this.level + 1); else if (this.stand.visible) this.stand.visible = false; else if (m > 45) this.slow = true;
    }
    wake() { if (this.on || !this.mix) return; this.on = true; const go = (t) => { if (!this.host?.isConnected || this.lost || this.off) { this.on = false; return; } requestAnimationFrame(go); const r = this.host.getBoundingClientRect(); if (this.view && !this.view.running && t - this.drawn > 30 && !document.hidden && r.bottom > 0 && r.top < innerHeight) this.render(this.view); }; requestAnimationFrame(go); }
  }
  const Z2 = new THREE.Color('#8c8577'), WHITE = new THREE.Color('#fff'); let stage, loading;
  const api = {
    get ready() { return !!stage && api.on && !stage.lost && !stage.slow; }, on: false,
    get state() { return stage && { on: api.ready, ms: stage.ms, level: stage.level, koala: stage.stand.visible, clip: stage.cur?.getClip().name, worn: stage.now, scene: stage.conf?.img }; },
    async attach(canvas, cfg) {
      if (!cfg.stage || calm.matches || !able()) { api.on = false; if (stage) { stage.off = true; stage.canvas.remove(); } window.ukoDrop.redraw(); return; }
      try { loading ??= (async () => { const s = new Stage(); await s.load(); return s; })(); stage = await loading; stage.off = false; if (await stage.attach(canvas, cfg)) { api.on = true; window.ukoDrop.redraw(); stage.wake(); } } catch (e) { api.on = false; console.info('Ukoala: playing the flat game.', e.message); }
    },
    draw(v) { const was = stage.view?.running; stage.render(v); if (!!was !== !!v.running) { stage.play(v.running ? 'strum' : 'idle'); if (v.running) { clearTimeout(stage.timer); stage.cur.timeScale = 2 / (v.chart.beat * 4) * 1; } } if (stage.slow) stage.canvas.remove(); },
    react(ok) { stage.play(ok ? 'cheer' : 'tryagain'); },
    _s: () => stage,
  };
  window.ukoStage = api; const c = window.ukoDrop?.config?.(); if (c) api.attach(document.getElementById(c.canvasId), c);
};
