// Real-time fur: the body is drawn in thin layers, each a little further along the brushed hair
// direction, and every layer keeps only the pixels where a strand passes through.
import * as THREE from 'three';
function rand(seed) { return () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
// Tiling 3D texture. strands: r = distance to nearest hair, g = its shade, b = its height. clumps: rgb = direction to the clump centre, a = shade
function cells(size, n, seed, clump) {
  const r = rand(seed), pt = new Float32Array(n * n * n * 5), data = new Uint8Array(size ** 3 * 4), k = n / size; for (let i = 0; i < pt.length; i++) pt[i] = r();
  let o = 0; for (let z = 0; z < size; z++) for (let y = 0; y < size; y++) for (let x = 0; x < size; x++, o += 4) {
    const px = (x + .5) * k, py = (y + .5) * k, pz = (z + .5) * k, bx = Math.floor(px - .5), by = Math.floor(py - .5), bz = Math.floor(pz - .5); let best = 99, id = 0, vx = 0, vy = 0, vz = 0;
    for (let i = 0; i < 8; i++) { const cx = bx + (i & 1), cy = by + (i >> 1 & 1), cz = bz + (i >> 2), j = (((cz + n) % n) * n * n + ((cy + n) % n) * n + (cx + n) % n) * 5;
      const dx = cx + .5 + (pt[j] - .5) * .8 - px, dy = cy + .5 + (pt[j + 1] - .5) * .8 - py, dz = cz + .5 + (pt[j + 2] - .5) * .8 - pz, d = dx * dx + dy * dy + dz * dz; if (d < best) { best = d; id = j; vx = dx; vy = dy; vz = dz; } }
    if (clump) { data[o] = 127.5 + 127.5 * Math.max(-1, Math.min(1, vx)); data[o + 1] = 127.5 + 127.5 * Math.max(-1, Math.min(1, vy)); data[o + 2] = 127.5 + 127.5 * Math.max(-1, Math.min(1, vz)); data[o + 3] = 255 * pt[id + 3]; }
    else { data[o] = 255 * Math.min(1, Math.sqrt(best)); data[o + 1] = 255 * pt[id + 3]; data[o + 2] = 255 * pt[id + 4]; data[o + 3] = 255; } }
  const t = new THREE.Data3DTexture(data, size, size, size); t.wrapS = t.wrapT = t.wrapR = THREE.RepeatWrapping; t.magFilter = THREE.LinearFilter; t.minFilter = clump ? THREE.LinearFilter : THREE.LinearMipmapLinearFilter; t.generateMipmaps = !clump; t.unpackAlignment = 1; t.needsUpdate = true; return t;
}
let hair, tuft;
export function makeFur(mesh, { density = 250, clumps = 26 } = {}) {
  hair ??= cells(64, 16, 7, false); tuft ??= cells(48, 12, 11, true);
  const g = mesh.geometry, geo = new THREE.InstancedBufferGeometry(); geo.index = g.index;
  for (const k of ['position', 'normal', 'uv', 'uv1', '_comb', 'skinIndex', 'skinWeight']) geo.setAttribute(k, g.attributes[k]);
  geo.setAttribute('side', g.attributes.color); 
  const setLayers = (n) => { const a = new Float32Array(n); for (let i = 0; i < n; i++) a[i] = 1 - i / (n - 1); geo.setAttribute('layer', new THREE.InstancedBufferAttribute(a, 1)); geo.instanceCount = n; };   // tips first: hidden layers are skipped early
  setLayers(28);
  const u = { skin: { value: mesh.material.map }, hair: { value: hair }, tuft: { value: tuft }, density: { value: density }, clumps: { value: clumps } };
  const mat = new THREE.MeshLambertMaterial(); mat.alphaToCoverage = true;
  // keep the canvas itself solid, otherwise the page background glows through every hair
  Object.assign(mat, { blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.ZeroFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor });
  mat.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, u);
    s.vertexShader = s.vertexShader.replace('#include <common>', `#include <common>
        attribute vec4 side; attribute float layer; attribute vec3 _comb; attribute vec2 uv1;
        varying vec3 vRest, vComb; varying vec4 vSide; varying vec4 vFur; varying float vUnder;`)
      .replace('#include <begin_vertex>', `
        vRest = position; vSide = side; vFur = vec4(uv, uv1.x, layer); vUnder = max(0., -normal.z); vec3 brushed = _comb + normal * .5;
        #ifdef USE_SKINNING
          brushed = (skinMatrix * vec4(brushed, 0.)).xyz;
        #endif
        vComb = normalize(normalMatrix * brushed);
        float len = max(0., 1. - uv1.y); vLen = len;   // glTF stores v upside down
        vec3 transformed = position + normal * len * (.78 * layer - .20 * layer * layer) + _comb * len * 1.25 * pow(layer, 1.35);`)
      .replace('varying vec4 vFur;', 'varying vec4 vFur; varying float vLen;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
        precision highp sampler3D; uniform sampler2D skin; uniform sampler3D hair, tuft; uniform float density, clumps;
        varying vec3 vRest, vComb; varying vec4 vSide; varying vec4 vFur; varying float vLen; varying float vUnder;`)
      .replace('#include <color_fragment>', `
        float l = vFur.w, longFur = smoothstep(.006, .040, vLen);
        
        vec4 c = texture(tuft, vRest * clumps / 12.); vec3 pull = (c.xyz * 2. - 1.) / clumps;
        vec3 q = vRest + pull * .62 * l * l * longFur;                       // strands lean together into tufts
        vec3 h = texture(hair, q * density / 16.).rgb;
        if (l > 0. && vLen < .002 + .004 * h.g) discard;
        float clumpEdge = length(c.xyz * 2. - 1.);
        float tall = (.60 + .40 * h.b) * (1. - .30 * longFur * smoothstep(.25, .85, clumpEdge));
        float a = l < .001 ? 1. : smoothstep(-.10, .12, .72 * (1. - pow(min(l / tall, 1.), 1.7)) - h.r);
        if (a < .08) discard;
        diffuseColor.a = a;
        vec3 front = texture2D(skin, vFur.xy).rgb * (1. + .95 * vUnder);   // the picture already has shade underneath
        vec3 base = mix(vSide.rgb * mix(.55, 1., vSide.a) * (.72 + .62 * h.g) * (.86 + .28 * c.a), front * mix(.97, 1., vSide.a), smoothstep(0., 1., vFur.z));
        float depth = mix(.86, mix(.50, 1.14, pow(l, .7)), longFur);          // roots sit in shadow
        diffuseColor.rgb = base * depth * mix(1., (.84 + .32 * h.g) * (.90 + .20 * c.a), longFur);`)
      .replace('#include <opaque_fragment>', `
        vec3 V = normalize(vViewPosition), T = normalize(vComb);
        #if NUM_DIR_LIGHTS > 0
          vec3 H = normalize(directionalLights[0].direction + V); float th = dot(T, H);
          outgoingLight += directionalLights[0].color * base * .06 * pow(max(0., 1. - th * th), 14.) * l * longFur;      // sheen along the hairs
          float edge = pow(1. - abs(dot(normalize(vNormal), V)), 3.);
          outgoingLight += (vec3(.20, .19, .185) + base * .5) * edge * l * longFur * .30;                                  // light glowing through the outer fur
        #endif
        #include <opaque_fragment>`);
  };
  const m = new THREE.SkinnedMesh(geo, mat); m.bind(mesh.skeleton, mesh.bindMatrix); m.frustumCulled = false; m.receiveShadow = true; m.name = 'fur-shells'; return { mesh: m, setLayers };
}
