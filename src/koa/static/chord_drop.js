/* Chord Drop — falling-chords rhythm game for Ukoala.
 *
 * Eucalyptus leaves (strums) fall down two lanes (down-strums left, up-strums
 * right) onto the koala's branch. Coloured bands behind the leaves show which
 * chord to hold, so the next change is visible before it arrives.
 *
 * When static/koala3d/koala3d.js is ready (root.ukoStage), it draws the scene, neck
 * and leaves in 3D on a canvas underneath, and this file draws only the text on top.
 *
 * Input: keyboard / touch taps, or the microphone (strum detection) so the
 * learner plays a real ukulele. The browser only gives live feedback; the
 * server re-scores the reported tap times with the same rules.
 *
 * Pure helpers (judge, nearestNote, OnsetDetector, medianOffset) are exported
 * for Node so they can be unit-tested without a browser.
 */
(function (root) {
  "use strict";

  // ------------------------------------------------------------------ helpers
  function judge(err, windows) {
    const e = Math.abs(err);
    if (e <= windows.perfect) return "perfect";
    if (e <= windows.good) return "good";
    return "miss";
  }

  /** Index of the closest unresolved note to time t within the good window, or -1. */
  function nearestNote(notes, resolved, t, lane, windows) {
    let best = -1;
    let bestErr = Infinity;
    for (let i = 0; i < notes.length; i++) {
      if (resolved[i]) continue;
      const err = t - notes[i].t;
      if (err < -windows.good) break; // notes are sorted by time
      if (lane && notes[i].dir !== lane) continue;
      if (Math.abs(err) <= windows.good && Math.abs(err) < Math.abs(bestErr)) {
        best = i;
        bestErr = err;
      }
    }
    return best;
  }

  /** Strum onset detector over a stream of short-block RMS levels (~6 ms blocks).
   *  Fires when a block is clearly louder than the average of the few blocks
   *  just before it (a strum's attack), even while earlier strums still ring.
   *  A refractory period stops one strum being counted twice. Tuned on
   *  synthetic strums with added noise: ~45-48 of 48 strums found with at
   *  most one false trigger unless playing very quietly in a noisy room. */
  class OnsetDetector {
    constructor(opts) {
      const o = opts || {};
      this.ratio = o.ratio || 1.4;
      this.floor = o.floor || 0.01;
      this.refractory = o.refractory || 0.09;
      this.size = o.history || 5;
      this.history = [];
      this.last = -Infinity;
    }
    push(rms, t) {
      const h = this.history;
      const prev = h.length ? h.reduce((a, b) => a + b, 0) / h.length : 0;
      const fired = rms > this.floor && rms > this.ratio * (prev + 1e-4) && t - this.last >= this.refractory;
      h.push(rms);
      if (h.length > this.size) h.shift();
      if (fired) this.last = t;
      return fired;
    }
  }

  /** Median timing error of taps against the nearest beat note (for calibration). */
  function medianOffset(noteTimes, tapTimes, maxErr) {
    const errs = [];
    for (const t of tapTimes) {
      let best = null;
      for (const n of noteTimes) {
        const e = t - n;
        if (Math.abs(e) <= maxErr && (best === null || Math.abs(e) < Math.abs(best))) best = e;
      }
      if (best !== null) errs.push(best);
    }
    if (errs.length < 3) return null;
    errs.sort((a, b) => a - b);
    const mid = Math.floor(errs.length / 2);
    return errs.length % 2 ? errs[mid] : (errs[mid - 1] + errs[mid]) / 2;
  }

  const api = { judge, nearestNote, OnsetDetector, medianOffset };
  root.ukoDrop = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (typeof document === "undefined") return; // Node: helpers only

  // --------------------------------------------------------------- the game
  const PALETTE = ["#E07856", "#4E6E8E", "#6FA58F", "#CDA349", "#9A7CB8", "#D27C9E", "#7E9A72", "#C08C6A"];
  const W = 560, H = 640, HIT_Y = 540, PX_PER_SEC = 230;
  const LANE_X = { D: 230, U: 350 }, LANE_W = 104;
  const KEYS_DOWN = ["f", "F", "ArrowDown", "ArrowLeft"];
  const KEYS_UP = ["j", "J", "ArrowUp", "ArrowRight"];

  let cfg = null;      // {chart, frets, mode, metronome, demo}
  let G = null;        // live round state
  let canvas = null, ctx = null, audio = null;
  const sampleCache = {};

  function offsetKey(mode) { return "ukoDropOffset_" + mode; }
  function getOffset(mode) {
    const v = parseFloat(root.localStorage && localStorage.getItem(offsetKey(mode)));
    return isFinite(v) ? v : 0;
  }

  function colorFor(chord) {
    const i = cfg.chart.chords.indexOf(chord);
    return PALETTE[(i < 0 ? 0 : i) % PALETTE.length];
  }

  /** The 3D scene, or null to draw the flat game. */
  function stage() { return root.ukoStage && root.ukoStage.ready ? root.ukoStage : null; }
  let repaint = null;  // draws the waiting screen again, e.g. once 3D has loaded
  function redraw() { if (!G && repaint) repaint(); }

  let outfitImg = null;

  function load(config) {
    stop(true);
    cfg = config;
    const layer = config.skin && config.skin.layer;
    outfitImg = null;
    if (layer && typeof Image !== "undefined") {
      outfitImg = new Image();
      outfitImg.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(layer);
    }
    canvas = document.getElementById(config.canvasId);
    if (!canvas) return;
    const dpr = root.devicePixelRatio || 1;
    canvas.width = W * dpr;
    canvas.height = H * dpr;
    canvas.style.width = "100%";
    // Never taller than the window, so the whole game stays in view.
    canvas.style.maxWidth = `min(${W}px, max(300px, calc((100vh - 270px) * ${W / H})))`;
    ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    drawIdle();
    if (root.ukoStage) root.ukoStage.attach(canvas, config);
  }

  // ------------------------------------------------------------------- audio
  async function ensureAudio() {
    if (!audio) audio = new (root.AudioContext || root.webkitAudioContext)();
    if (audio.state === "suspended") await audio.resume();
    return audio;
  }

  async function loadStrums(chords) {
    const jobs = [];
    for (const chord of chords) {
      for (const dir of ["D", "U"]) {
        const key = dir + ":" + chord;
        if (sampleCache[key]) continue;
        jobs.push(fetch("/audio/strum/" + dir + "?chord=" + encodeURIComponent(chord))
          .then(r => r.arrayBuffer())
          .then(b => audio.decodeAudioData(b))
          .then(buf => { sampleCache[key] = buf; })
          .catch(() => {}));
      }
    }
    await Promise.all(jobs);
  }

  function playStrum(chord, dir, when) {
    const buf = sampleCache[dir + ":" + chord];
    if (!buf || !audio) return;
    const src = audio.createBufferSource();
    const gain = audio.createGain();
    gain.gain.value = 0.55;
    src.buffer = buf;
    src.connect(gain).connect(audio.destination);
    src.start(when || 0);
    return src;
  }

  function scheduleClicks(chart, ctxStart) {
    const beats = Math.round(chart.duration / chart.beat);
    for (let k = 0; k < beats; k++) {
      const t = ctxStart + k * chart.beat;
      const osc = audio.createOscillator();
      const gain = audio.createGain();
      osc.frequency.value = k % chart.beats_per_bar === 0 ? 1500 : 1000;
      gain.gain.setValueAtTime(0.0001, t);
      gain.gain.exponentialRampToValueAtTime(k < chart.count_in / chart.beat ? 0.35 : 0.18, t + 0.005);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.05);
      osc.connect(gain).connect(audio.destination);
      osc.start(t);
      osc.stop(t + 0.06);
      G.scheduled.push(osc);
    }
  }

  // ---------------------------------------------------------------- mic input
  async function startMic() {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
    });
    const src = audio.createMediaStreamSource(stream);
    const proc = audio.createScriptProcessor(1024, 1, 1);
    const mute = audio.createGain();
    mute.gain.value = 0;
    src.connect(proc);
    proc.connect(mute).connect(audio.destination);
    const det = new OnsetDetector();
    const sub = 256;
    proc.onaudioprocess = (ev) => {
      if (!G || !G.running) return;
      const data = ev.inputBuffer.getChannelData(0);
      const sr = ev.inputBuffer.sampleRate;
      const nowSong = songTime(performance.now());
      const blockStart = nowSong - data.length / sr;
      let peak = 0;
      for (let o = 0; o + sub <= data.length; o += sub) {
        let sum = 0;
        for (let i = o; i < o + sub; i++) sum += data[i] * data[i];
        const rms = Math.sqrt(sum / sub);
        peak = Math.max(peak, rms);
        const t = blockStart + (o + sub) / sr;
        if (det.push(rms, t)) registerTap(t, null, true);
      }
      G.level = Math.max(peak, G.level * 0.85);
      if (!G.calibrate) captureForChordCheck(data, sr, blockStart);
    };
    G.mic = { stream, proc, src, mute };
  }

  // Collects ~0.8s of audio after each chord change and sends it to the
  // server, which runs the personalised chord recogniser on it.
  function captureForChordCheck(data, sr, blockStart) {
    const segs = cfg.chart.segments;
    const t = blockStart;
    if (G.capture === null) {
      for (let s = G.nextSegCheck; s < segs.length; s++) {
        const from = segs[s].start + 0.12;
        const to = Math.min(segs[s].end - 0.05, from + 0.8);
        if (t >= from && t < to && to - from > 0.3) {
          G.capture = { seg: s, to: to, chunks: [], sr: sr };
          G.nextSegCheck = s + 1;
          break;
        }
        if (t < from) break;
      }
    }
    if (G.capture) {
      G.capture.chunks.push(new Float32Array(data));
      if (t + data.length / sr >= G.capture.to) {
        sendChordCheck(G.capture);
        G.capture = null;
      }
    }
  }

  function sendChordCheck(cap) {
    const total = cap.chunks.reduce((n, c) => n + c.length, 0);
    const ratio = Math.max(1, Math.floor(cap.sr / 16000));
    const out = new Float32Array(Math.floor(total / ratio));
    let k = 0, j = 0;
    for (const c of cap.chunks) for (let i = 0; i < c.length; i++, j++) if (j % ratio === 0 && k < out.length) out[k++] = c[i];
    const bytes = new Uint8Array(out.buffer);
    let bin = "";
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    const seg = cfg.chart.segments[cap.seg];
    if (typeof emitEvent === "function") {
      emitEvent("drop_chord", { seg: cap.seg, chord: seg.chord, sr: Math.floor(cap.sr / ratio), b64: btoa(bin) });
    }
  }

  function chordResult(seg, ok, heard) {
    if (G) G.checks[seg] = { ok: ok, heard: heard };
  }

  // -------------------------------------------------------------- the round
  function songTime(perfMs) { return (perfMs - G.perfStart) / 1000; }

  async function play(opts) {
    const o = opts || {};
    if (!cfg) return;
    stop(true);
    await ensureAudio();
    const chart = o.calibrate ? cfg.calibration : cfg.chart;
    const mode = cfg.mode;
    G = {
      chart: chart,
      mode: mode,
      demo: !!o.demo,
      calibrate: !!o.calibrate,
      offset: getOffset(mode),
      running: false,
      resolved: new Array(chart.notes.length).fill(false),
      grades: new Array(chart.notes.length).fill(null),
      taps: [],
      score: 0, combo: 0, maxCombo: 0, hits: 0, judged: 0,
      flash: null, sparks: [], bounce: 0, level: 0,
      checks: {}, capture: null, nextSegCheck: 0,
      scheduled: [], heardFlash: 0,
    };
    if (mode === "tap" || G.demo) await loadStrums(chart.chords);
    if (mode === "mic" && !G.demo) {
      try { await startMic(); } catch (e) {
        G = null;
        drawIdle("Microphone blocked — allow mic access, or switch to Tap mode.");
        return;
      }
    }
    const lead = 0.25;
    G.perfStart = performance.now() + lead * 1000;
    const latency = (audio.baseLatency || 0) + (audio.outputLatency || 0);
    const ctxStart = audio.currentTime + lead - latency;
    if (cfg.metronome || G.calibrate) scheduleClicks(chart, ctxStart);
    if (G.demo) {
      for (const n of chart.notes) {
        const src = playStrum(n.chord, n.dir, ctxStart + n.t);
        if (src) G.scheduled.push(src);
      }
    }
    G.running = true;
    canvas.focus && canvas.focus();
    G.raf = requestAnimationFrame(frame);
  }

  function stop(silent) {
    if (!G) return;
    G.running = false;
    if (G.raf) cancelAnimationFrame(G.raf);
    for (const s of G.scheduled) { try { s.stop(); } catch (e) {} }
    if (G.mic) {
      G.mic.proc.onaudioprocess = null;
      G.mic.stream.getTracks().forEach(t => t.stop());
      try { G.mic.src.disconnect(); G.mic.proc.disconnect(); } catch (e) {}
    }
    const wasRunning = !silent;
    const finished = G;
    G = null;
    if (wasRunning) drawIdle("Stopped.");
    return finished;
  }

  function registerTap(t, lane, fromMic) {
    if (!G || !G.running || G.demo) return;
    const tt = t - G.offset;
    G.taps.push({ t: Math.round(tt * 10000) / 10000, lane: lane });
    if (fromMic) G.heardFlash = 1;
    const chart = G.chart;
    const idx = nearestNote(chart.notes, G.resolved, tt, G.mode === "mic" ? null : lane, chart.windows);
    if (idx < 0) {
      if (G.mode !== "mic") { G.combo = 0; showFlash("miss", lane || "D"); }
      return;
    }
    const note = chart.notes[idx];
    const grade = judge(tt - note.t, chart.windows);
    G.resolved[idx] = true;
    G.grades[idx] = grade;
    G.judged++;
    G.hits++;
    G.combo++;
    G.maxCombo = Math.max(G.maxCombo, G.combo);
    G.score += (grade === "perfect" ? 100 : 50) * (1 + Math.floor((G.combo - 1) / 10));
    showFlash(grade, note.dir);
    G.bounce = 1;
    for (let k = 0; k < 10; k++) {
      G.sparks.push({ x: LANE_X[note.dir], y: HIT_Y, vx: (Math.random() - 0.5) * 220,
        vy: -Math.random() * 260, life: 0.6, color: colorFor(note.chord) });
    }
    if (G.mode === "tap") playStrum(note.chord, note.dir);
  }

  function showFlash(grade, lane) { G.flash = { grade: grade, lane: lane, life: 0.5 }; }

  function frame() {
    if (!G || !G.running) return;
    const chart = G.chart;
    const now = songTime(performance.now());
    // demo mode taps itself with a little human-like jitter
    if (G.demo) {
      for (let i = 0; i < chart.notes.length; i++) {
        if (!G.resolved[i] && now >= chart.notes[i].t) {
          G.resolved[i] = true; G.grades[i] = "perfect"; G.combo++; G.hits++; G.judged++;
          G.score += 100 * (1 + Math.floor((G.combo - 1) / 10));
          G.maxCombo = Math.max(G.maxCombo, G.combo);
          showFlash("perfect", chart.notes[i].dir); G.bounce = 1;
        }
      }
    }
    // expire missed notes
    for (let i = 0; i < chart.notes.length; i++) {
      if (G.resolved[i]) continue;
      if (now - G.offset - chart.notes[i].t > chart.windows.good) {
        G.resolved[i] = true; G.grades[i] = "miss"; G.combo = 0; G.judged++;
        showFlash("miss", chart.notes[i].dir);
      } else if (chart.notes[i].t > now) break;
    }
    draw(now);
    if (now > chart.duration + 0.6) { finish(); return; }
    G.raf = requestAnimationFrame(frame);
  }

  function finish() {
    const g = stop(true);
    if (!g) return;
    if (g.calibrate) {
      const off = medianOffset(g.chart.notes.map(n => n.t), g.taps.map(x => x.t + g.offset), 0.3);
      if (off !== null && root.localStorage) localStorage.setItem(offsetKey(g.mode), String(off));
      drawIdle(off === null ? "Calibration needs at least 3 taps near the clicks — try again."
        : "Calibrated: your " + (g.mode === "mic" ? "strums land " : "taps land ") +
          Math.round(Math.abs(off) * 1000) + " ms " + (off >= 0 ? "late" : "early") + " — corrected.");
      if (typeof emitEvent === "function") emitEvent("drop_calibrated", { mode: g.mode, offset: off });
      return;
    }
    drawResultCard(g);
    if (stage() && !g.demo) stage().react(g.hits >= g.chart.notes.length * 0.6);
    if (typeof emitEvent === "function") {
      emitEvent("drop_done", { taps: g.taps, mode: g.mode, demo: g.demo, offset: g.offset,
        checks: g.checks, chart_id: g.chart.id, bpm: g.chart.bpm });
    }
  }

  // ------------------------------------------------------------------ input
  function onKey(e) {
    if (!G || !G.running || e.repeat) return;
    const t = songTime(e.timeStamp || performance.now());
    if (KEYS_DOWN.includes(e.key)) { registerTap(t, "D"); e.preventDefault(); }
    else if (KEYS_UP.includes(e.key)) { registerTap(t, "U"); e.preventDefault(); }
    else if (e.key === " ") { registerTap(t, null); e.preventDefault(); }
    else if (e.key === "Escape") { stop(); }
  }
  function onPointer(e) {
    if (!G || !G.running || e.target !== canvas) return;
    const rect = canvas.getBoundingClientRect();
    const x = (e.clientX - rect.left) / rect.width * W;
    registerTap(songTime(e.timeStamp || performance.now()), x < (LANE_X.D + LANE_X.U) / 2 ? "D" : "U");
    e.preventDefault();
  }
  document.addEventListener("keydown", onKey);
  document.addEventListener("pointerdown", onPointer);

  // ---------------------------------------------------------------- drawing
  function y(t, now) { return HIT_Y - (t - now) * PX_PER_SEC; }

  function roundRect(x, y0, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y0);
    ctx.arcTo(x + w, y0, x + w, y0 + h, r);
    ctx.arcTo(x + w, y0 + h, x, y0 + h, r);
    ctx.arcTo(x, y0 + h, x, y0, r);
    ctx.arcTo(x, y0, x + w, y0, r);
    ctx.closePath();
  }

  // Scenes bought in the Koala's Den. ink/sub = text colours that read on that sky.
  const SCENES = {
    scene_meadow: { sky: ["#E6EDF3", "#F3EBDD", "#E9DCC4"], hills: "rgba(143,166,140,.35)", ink: "#3E5C78", sub: "#6B6152" },
    scene_beach: { sky: ["#F7C59F", "#F4A988", "#EBD3A2"], hills: "rgba(94,143,184,.45)", ink: "#7A3E2E", sub: "#8E5A44", sun: "#FCE38A" },
    scene_campfire: { sky: ["#2B3350", "#46406A", "#5C4A3A"], hills: "rgba(30,34,52,.7)", ink: "#F8E7C8", sub: "#D9C6A5", stars: 30, glow: "rgba(242,153,74,.35)" },
    scene_stars: { sky: ["#141B33", "#26305A", "#3A3F6E"], hills: "rgba(14,18,36,.75)", ink: "#EAF0FF", sub: "#B9C3E6", stars: 90, moon: true },
  };
  function scene() { return SCENES[(cfg && cfg.skin && cfg.skin.scene) || "scene_meadow"] || SCENES.scene_meadow; }

  function drawBackground() {
    const sc = scene();
    const g = ctx.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, sc.sky[0]);
    g.addColorStop(0.65, sc.sky[1]);
    g.addColorStop(1, sc.sky[2]);
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);
    if (sc.stars) {
      ctx.fillStyle = "rgba(255,255,255,.8)";
      for (let i = 0; i < sc.stars; i++) {
        const sx = (i * 197) % W, sy = (i * 89) % 420;  // fixed pattern, no flicker
        ctx.fillRect(sx, sy, i % 5 === 0 ? 2 : 1, i % 5 === 0 ? 2 : 1);
      }
    }
    if (sc.moon) { ctx.fillStyle = "#F4F1DE"; ctx.beginPath(); ctx.arc(470, 110, 26, 0, Math.PI * 2); ctx.fill(); }
    if (sc.sun) { ctx.fillStyle = sc.sun; ctx.beginPath(); ctx.arc(110, 430, 46, 0, Math.PI * 2); ctx.fill(); }
    if (sc.glow) {
      const gl = ctx.createRadialGradient(52, H - 40, 10, 52, H - 40, 260);
      gl.addColorStop(0, sc.glow); gl.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = gl; ctx.fillRect(0, 0, W, H);
    }
    // distant hills (the sea, at the beach)
    ctx.fillStyle = sc.hills;
    ctx.beginPath();
    ctx.moveTo(0, 470);
    for (let x = 0; x <= W; x += 20) ctx.lineTo(x, 450 + Math.sin(x / 70) * (sc.sun ? 4 : 22));
    ctx.lineTo(W, H); ctx.lineTo(0, H); ctx.fill();
    // lanes
    for (const lane of ["D", "U"]) {
      ctx.fillStyle = "rgba(253,251,246,.72)";
      roundRect(LANE_X[lane] - LANE_W / 2, 70, LANE_W, H - 90, 18);
      ctx.fill();
    }
  }

  function drawSegments(now) {
    const segs = G ? G.chart.segments : cfg.chart.segments;
    for (let s = 0; s < segs.length; s++) {
      const seg = segs[s];
      const top = y(seg.end, now), bottom = y(seg.start, now);
      if (bottom < 60 || top > H) continue;
      const c = colorFor(seg.chord);
      ctx.fillStyle = c + "26";
      ctx.fillRect(LANE_X.D - LANE_W / 2, Math.max(70, top), LANE_X.U - LANE_X.D + LANE_W, Math.min(H - 20, bottom) - Math.max(70, top));
      // chord-change edge + name tag on the left
      if (bottom > 70 && bottom < H - 20) {
        ctx.strokeStyle = c;
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.moveTo(LANE_X.D - LANE_W / 2, bottom);
        ctx.lineTo(LANE_X.U + LANE_W / 2, bottom);
        ctx.stroke();
        ctx.fillStyle = c;
        roundRect(92, bottom - 30, 64, 30, 10);
        ctx.fill();
        ctx.fillStyle = "#fff";
        ctx.font = "bold 18px Nunito, sans-serif";
        ctx.textAlign = "center";
        ctx.fillText(seg.chord, 124, bottom - 9);
        const check = G && G.checks[s];
        if (check) {
          ctx.font = "16px sans-serif";
          ctx.fillText(check.ok ? "✓" : "✗", 166, bottom - 9);
        }
      }
    }
  }

  function drawLeaf(x, yy, color, dir, ring) {
    ctx.save();
    ctx.translate(x, yy);
    ctx.rotate(dir === "D" ? -0.5 : 0.5);
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.ellipse(0, 0, 30, 17, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "rgba(255,255,255,.55)";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(-24, 0); ctx.lineTo(24, 0);
    ctx.stroke();
    ctx.restore();
    if (ring) {
      ctx.strokeStyle = "#3E3A33";
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.ellipse(x, yy, 36, 24, 0, 0, Math.PI * 2);
      ctx.stroke();
    }
    ctx.fillStyle = "#fff";
    ctx.font = "bold 20px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(dir === "D" ? "↓" : "↑", x, yy + 7);
  }

  function drawNotes(now) {
    const notes = (G ? G.chart : cfg.chart).notes;
    for (let i = 0; i < notes.length; i++) {
      const n = notes[i];
      const yy = y(n.t, now);
      if (yy < 40) break;
      if (yy > H + 30) continue;
      if (G && G.resolved[i] && G.grades[i] !== "miss") continue;
      const missed = G && G.grades[i] === "miss";
      ctx.globalAlpha = missed ? 0.25 : 1;
      drawLeaf(LANE_X[n.dir], yy, colorFor(n.chord), n.dir, n.change && i > 0);
      ctx.globalAlpha = 1;
    }
  }

  function drawBranchAndKoala() {
    // branch = hit line
    ctx.strokeStyle = "#8B6A43";
    ctx.lineWidth = 12;
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.moveTo(20, HIT_Y + 4);
    ctx.quadraticCurveTo(W / 2, HIT_Y - 6, W - 20, HIT_Y + 6);
    ctx.stroke();
    ctx.lineCap = "butt";
    for (const lane of ["D", "U"]) {
      ctx.strokeStyle = "rgba(78,110,142,.55)";
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.ellipse(LANE_X[lane], HIT_Y, 36, 24, 0, 0, Math.PI * 2);
      ctx.stroke();
      ctx.fillStyle = "rgba(62,58,51,.55)";
      ctx.font = "bold 13px Nunito, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(lane === "D" ? "F / ←" : "J / →", LANE_X[lane], HIT_Y + 46);
    }
    // koala on the branch
    const b = G ? G.bounce : 0;
    const kx = 52, ky = HIT_Y - 26 - b * 10;
    ctx.fillStyle = "#9BA6AC";
    for (const ex of [-20, 20]) { ctx.beginPath(); ctx.arc(kx + ex, ky - 14, 13, 0, Math.PI * 2); ctx.fill(); }
    ctx.fillStyle = "#E7C3B7";
    for (const ex of [-20, 20]) { ctx.beginPath(); ctx.arc(kx + ex, ky - 14, 7, 0, Math.PI * 2); ctx.fill(); }
    ctx.fillStyle = "#9BA6AC";
    ctx.beginPath(); ctx.ellipse(kx, ky, 26, 23, 0, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = "#3A3A3A";
    for (const ex of [-9, 9]) { ctx.beginPath(); ctx.arc(kx + ex, ky - 4, 3, 0, Math.PI * 2); ctx.fill(); }
    ctx.fillStyle = "#565A5D";
    ctx.beginPath(); ctx.ellipse(kx, ky + 7, 8, 6, 0, 0, Math.PI * 2); ctx.fill();
    // outfit from the Koala's Den
    const skin = (cfg && cfg.skin) || {};
    if (skin.uke) {
      ctx.fillStyle = skin.uke[0]; ctx.strokeStyle = skin.uke[1]; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.ellipse(kx + 20, ky + 28, 12, 9, -0.25, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.fillStyle = skin.uke[1]; ctx.fillRect(kx - 14, ky + 30, 26, 4);
    }
    // Hat and glasses come from the mascot's own artwork (koala units: head centre
    // (110, 88), half-width 60), scaled onto this smaller head.
    if (outfitImg && outfitImg.complete && outfitImg.naturalWidth) {
      const s = 26 / 60;
      ctx.drawImage(outfitImg, kx - 110 * s, ky - (88 + 30) * s, 220 * s, 240 * s);
    }
  }

  function drawChordDiagram(chord, x, yy, scale, label) {
    const frets = cfg.frets[chord];
    if (!frets) return;
    const strings = ["G", "C", "E", "A"];
    const sw = 14 * scale, fh = 16 * scale;
    ctx.fillStyle = "rgba(253,251,246,.92)";
    const cardW = Math.max(sw * 3 + 20, 76);
    roundRect(x + sw * 1.5 - cardW / 2, yy - 34, cardW, fh * 4 + 52, 12);
    ctx.fill();
    ctx.fillStyle = "#6B6152";
    ctx.font = "bold 11px Nunito, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(label, x + sw * 1.5, yy - 20);
    ctx.fillStyle = colorFor(chord);
    ctx.font = "bold " + Math.round(17 * scale) + "px Nunito, sans-serif";
    ctx.fillText(chord, x + sw * 1.5, yy - 4);
    ctx.strokeStyle = "#6b6152";
    ctx.lineWidth = 1;
    for (let s = 0; s < 4; s++) { ctx.beginPath(); ctx.moveTo(x + s * sw, yy + 4); ctx.lineTo(x + s * sw, yy + 4 + fh * 4); ctx.stroke(); }
    for (let f = 0; f <= 4; f++) {
      ctx.lineWidth = f === 0 ? 3 : 1;
      ctx.beginPath(); ctx.moveTo(x, yy + 4 + f * fh); ctx.lineTo(x + sw * 3, yy + 4 + f * fh); ctx.stroke();
    }
    ctx.fillStyle = colorFor(chord);
    strings.forEach((s, i) => {
      const fr = frets[s];
      if (fr > 0 && fr <= 4) {
        ctx.beginPath(); ctx.arc(x + i * sw, yy + 4 + (fr - 0.5) * fh, 5 * scale, 0, Math.PI * 2); ctx.fill();
      }
    });
  }

  function drawHud(now) {
    const chart = G ? G.chart : cfg.chart;
    // progress bar
    ctx.fillStyle = "rgba(78,110,142,.15)";
    roundRect(20, 18, W - 40, 8, 4); ctx.fill();
    ctx.fillStyle = "#CDA349";
    roundRect(20, 18, (W - 40) * Math.max(0, Math.min(1, now / chart.duration)), 8, 4); ctx.fill();
    ctx.textAlign = "left";
    ctx.fillStyle = stage() ? "#3E5C78" : scene().ink;
    ctx.font = "bold 22px Fraunces, Georgia, serif";
    ctx.fillText(G ? String(G.score) : "0", 20, 54);
    ctx.font = "bold 13px Nunito, sans-serif";
    ctx.fillStyle = stage() ? "#6B6152" : scene().sub;
    const acc = G && G.judged ? Math.round(100 * G.hits / G.judged) + "%" : "–";
    ctx.fillText("combo " + (G ? G.combo : 0) + "  ·  " + acc, 20, 72);
    // current + next chord diagrams on the right
    const segs = chart.segments;
    let cur = 0;
    while (cur + 1 < segs.length && segs[cur + 1].start <= now) cur++;
    drawChordDiagram(segs[cur].chord, W - 96, 120, 1.0, now < chart.count_in ? "FIRST" : "NOW");
    if (cur + 1 < segs.length && now >= chart.count_in - chart.beat * 2) {
      const beatsAway = Math.max(0, Math.ceil((segs[cur + 1].start - now) / chart.beat));
      drawChordDiagram(segs[cur + 1].chord, W - 96, 265, 0.85, "NEXT IN " + beatsAway);
    }
    // count-in
    if (G && now < chart.count_in && now > -0.2) {
      const left = Math.ceil((chart.count_in - now) / chart.beat);
      ctx.fillStyle = stage() ? "#FFF8E8" : scene().ink;
      if (stage()) { ctx.shadowColor = "rgba(40,26,18,.8)"; ctx.shadowBlur = 18; }
      ctx.globalAlpha = 0.85;
      ctx.font = "bold 84px Fraunces, Georgia, serif";
      ctx.textAlign = "center";
      ctx.fillText(String(Math.min(left, chart.beats_per_bar * 2)), (LANE_X.D + LANE_X.U) / 2, 300);
      ctx.shadowBlur = 0;
      ctx.globalAlpha = 1;
    }
    // judgement flash
    if (G && G.flash && G.flash.life > 0) {
      const colors = { perfect: "#5E9E6E", good: "#CDA349", miss: "#C25B4C" };
      ctx.globalAlpha = Math.min(1, G.flash.life * 2.5);
      ctx.fillStyle = colors[G.flash.grade];
      ctx.font = "bold 24px Nunito, sans-serif";
      ctx.textAlign = "center";
      if (stage()) { ctx.strokeStyle = "rgba(255,250,238,.92)"; ctx.lineWidth = 6; ctx.lineJoin = "round";
        ctx.strokeText(G.flash.grade.toUpperCase(), LANE_X[G.flash.lane], HIT_Y - 50 - (0.5 - G.flash.life) * 40); }
      ctx.fillText(G.flash.grade.toUpperCase(), LANE_X[G.flash.lane], HIT_Y - 50 - (0.5 - G.flash.life) * 40);
      ctx.globalAlpha = 1;
    }
    // mic level meter
    if (G && G.mode === "mic" && !G.demo) {
      ctx.fillStyle = "rgba(78,110,142,.15)";
      roundRect(20, 84, 90, 8, 4); ctx.fill();
      ctx.fillStyle = G.heardFlash > 0.3 ? "#5E9E6E" : "#4E6E8E";
      roundRect(20, 84, Math.min(90, G.level * 600), 8, 4); ctx.fill();
      ctx.fillStyle = stage() ? "#6B6152" : scene().sub;
      ctx.font = "11px Nunito, sans-serif";
      ctx.textAlign = "left";
      ctx.fillText("listening…", 20, 106);
    }
  }

  function drawSparks(dt) {
    if (!G) return;
    for (const p of G.sparks) {
      p.life -= dt; p.x += p.vx * dt; p.y += p.vy * dt; p.vy += 600 * dt;
      if (p.life <= 0) continue;
      ctx.globalAlpha = Math.max(0, p.life / 0.6);
      ctx.fillStyle = p.color;
      ctx.beginPath(); ctx.arc(p.x, p.y, 4, 0, Math.PI * 2); ctx.fill();
    }
    ctx.globalAlpha = 1;
    G.sparks = G.sparks.filter(p => p.life > 0);
  }

  let lastDraw = 0;
  function draw(now) {
    const t = performance.now() / 1000;
    const dt = Math.min(0.05, lastDraw ? t - lastDraw : 0.016);
    lastDraw = t;
    if (G) {
      G.bounce = Math.max(0, G.bounce - dt * 5);
      if (G.flash) G.flash.life -= dt;
      G.heardFlash = Math.max(0, G.heardFlash - dt * 4);
    }
    const st = stage();
    if (st) {
      ctx.clearRect(0, 0, W, H);
      st.draw({ now: now, chart: G ? G.chart : cfg.chart, resolved: G && G.resolved, grades: G && G.grades,
        checks: G && G.checks, flash: G && G.flash, bounce: G ? G.bounce : 0, running: !!G, colour: colorFor });
      drawStageText();
    } else {
      drawBackground();
      drawSegments(now);
      drawNotes(now);
      drawBranchAndKoala();
    }
    drawSparks(dt);
    drawHud(now);
  }

  /** Labels and backings that keep text readable over the 3D scene. */
  function drawStageText() {
    ctx.fillStyle = "rgba(253,251,246,.88)";
    roundRect(12, 32, 142, G && G.mode === "mic" && !G.demo ? 84 : 50, 14); ctx.fill();
    ctx.font = "bold 13px Nunito, sans-serif";
    ctx.textAlign = "center";
    for (const lane of ["D", "U"]) {
      ctx.fillStyle = "rgba(40,26,18,.72)";
      roundRect(LANE_X[lane] - 25, HIT_Y + 40, 50, 22, 11); ctx.fill();
      ctx.fillStyle = "#fff";
      ctx.fillText(lane === "D" ? "F / ←" : "J / →", LANE_X[lane], HIT_Y + 56);
    }
  }

  function drawIdle(message) {
    if (!ctx || !cfg) return;
    repaint = () => drawIdle(message);
    draw(cfg.chart.count_in - 0.6);
    ctx.fillStyle = "rgba(253,251,246,.9)";
    roundRect(104, 250, 334, 110, 18); ctx.fill();
    ctx.fillStyle = "#3E5C78";
    ctx.textAlign = "center";
    ctx.font = "bold 22px Fraunces, Georgia, serif";
    ctx.fillText(cfg.chart.title || "Chord Drop", 271, 288);
    ctx.font = "14px Nunito, sans-serif";
    ctx.fillStyle = "#6b6152";
    wrap(message || (cfg.mode === "mic" ? "Press Play, then strum your ukulele on each leaf." :
      "Press Play. Tap F / ← for down-strums, J / → for up-strums."), 271, 316, 300, 18);
  }

  function drawResultCard(g) {
    if (!ctx) return;
    drawIdle(" ");
    repaint = () => drawResultCard(g);
    ctx.fillStyle = "#3E5C78";
    ctx.textAlign = "center";
    ctx.font = "bold 18px Nunito, sans-serif";
    const acc = g.chart.notes.length ? Math.round(100 * g.hits / g.chart.notes.length) : 0;
    ctx.fillText(g.demo ? "That's how it sounds — your turn!" : g.score + " pts · " + acc + "%", 271, 330);
  }

  function wrap(text, x, yy, maxW, lh) {
    const words = text.split(" ");
    let line = "";
    for (const w of words) {
      const test = line ? line + " " + w : w;
      if (ctx.measureText(test).width > maxW && line) { ctx.fillText(line, x, yy); line = w; yy += lh; }
      else line = test;
    }
    ctx.fillText(line, x, yy);
  }

  /** Live round info (also handy for automated browser tests). */
  function status() {
    return G ? { running: G.running, perfStart: G.perfStart, score: G.score, hits: G.hits,
      taps: G.taps.length, chart: G.chart.id } : null;
  }

  function config() { return cfg; }

  Object.assign(api, { load, redraw, play, stop, chordResult, getOffset, status, config });
})(typeof window !== "undefined" ? window : globalThis);
