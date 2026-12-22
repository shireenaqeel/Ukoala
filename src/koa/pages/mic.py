"""Microphone capture shared by the Ear Trainer and the Journey's mic checks."""

import base64
import json

import numpy as np
from nicegui import run, ui

from koa.ml import ear_profile, recognition
from koa.ml.recognition import extract_chroma

# Records ~1.6s of mic audio, decodes it to PCM in the browser, decimates to
# ~16 kHz, and returns the Float32 samples as base64 so Python can run chroma.
_RECORD_JS = """
return (async () => {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({audio: true});
    const rec = new MediaRecorder(stream);
    const chunks = [];
    rec.ondataavailable = e => chunks.push(e.data);
    rec.start();
    await new Promise(r => setTimeout(r, 1600));
    await new Promise(r => { rec.onstop = r; rec.stop(); });
    stream.getTracks().forEach(t => t.stop());
    const buf = await (new Blob(chunks)).arrayBuffer();
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const audio = await ctx.decodeAudioData(buf);
    const data = audio.getChannelData(0);
    const ratio = Math.max(1, Math.floor(audio.sampleRate / 16000));
    const out = new Float32Array(Math.floor(data.length / ratio));
    for (let i = 0; i < out.length; i++) out[i] = data[i * ratio];
    const bytes = new Uint8Array(out.buffer);
    let bin = '';
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return JSON.stringify({sr: Math.floor(audio.sampleRate / ratio), b64: btoa(bin)});
  } catch (e) {
    return JSON.stringify({error: String(e)});
  }
})();
"""


async def record_chord() -> dict:
    """Record a short clip and classify it.

    Returns ``{"chord", "confidence", "chroma"}`` or ``{"error": message}``.
    Only the 12-number chroma summary is kept, never the audio itself.
    """
    try:
        raw = await ui.run_javascript(_RECORD_JS, timeout=12.0)
    except Exception:
        return {"error": "Couldn't reach the microphone. Try again."}
    data = json.loads(raw) if raw else {}
    if not raw or data.get("error"):
        return {"error": "Microphone blocked or unavailable — check browser permissions."}
    samples = np.frombuffer(base64.b64decode(data["b64"]), dtype=np.float32)
    if samples.size < 512 or float(np.max(np.abs(samples))) < 1e-3:
        return {"error": "That was too quiet — play a bit louder and try again."}
    chroma = extract_chroma(samples, int(data["sr"]))
    await run.io_bound(recognition.get_baseline)  # may still be training just after start-up
    chord, confidence = ear_profile.recognizer().predict(chroma)
    return {"chord": chord, "confidence": confidence, "chroma": chroma}
