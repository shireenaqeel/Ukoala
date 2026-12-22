"""Mic-based chord recognition (headline ML feature).

Pipeline: recorded audio samples -> 12-bin chroma feature (pure numpy FFT) ->
a classifier that predicts which chord was played. The classifier is trained on
*synthetic* chroma generated from the app's own chord synthesizer plus noise, so
no external dataset is needed. scikit-learn is used if available; otherwise a
numpy nearest-centroid classifier (trained the same way) is the fallback, which
keeps the feature working even where sklearn has no wheel.

Personalisation: chroma from the learner's own labelled recordings (a short
calibration where they play each chord a few times) is added to the synthetic
training set with extra weight, so the model adapts to their instrument, room
and microphone. ``evaluate_personal`` measures accuracy on *real* recordings
with k-fold cross-validation, comparing the synthetic-only model against the
personalised one on clips it was not trained on.
"""

import threading
from functools import lru_cache

import numpy as np

from koa.audio.synth import SAMPLE_RATE, chord_samples
from koa.data.chords import CHORDS

# pitch class of each open string (C=0, C#=1, ... B=11)
_OPEN_PC = {"G": 7, "C": 0, "E": 4, "A": 9}


def _new_classifier():
    """The stronger scikit-learn model, or None if it isn't installed.

    Imported here rather than at the top because loading scikit-learn is more
    than half of the app's start-up time on a small server.
    """
    try:
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
    except Exception:  # pragma: no cover - depends on environment
        return None
    return make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, C=5.0))


def chord_pitch_classes(chord: dict) -> set[int]:
    """The pitch classes sounded by a chord's fretting (music-theory ground truth)."""
    pcs = set()
    for string, fret in chord["frets"].items():
        if fret is None:
            continue
        pcs.add((_OPEN_PC[string] + fret) % 12)
    return pcs


def chord_template(chord: dict) -> np.ndarray:
    """Unit-length 12-bin vector marking a chord's exact pitch classes.

    Used as a music-theory prior so chords that differ by a single note
    (e.g. Am {A,C,E} vs F {A,C,F}) can still be told apart even when the
    trained classifier leans on the pitch classes they share.
    """
    v = np.zeros(12)
    for pc in chord_pitch_classes(chord):
        v[pc] = 1.0
    norm = np.linalg.norm(v)
    return v / norm if norm > 0 else v


def extract_chroma(samples: np.ndarray, sample_rate: int, n_fft: int = 4096, hop: int = 2048) -> np.ndarray:
    """Fold an audio clip's spectral energy into 12 pitch-class bins (L2-normalised)."""
    samples = np.asarray(samples, dtype=np.float64)
    if samples.size < n_fft:
        samples = np.pad(samples, (0, n_fft - samples.size))

    freqs = np.fft.rfftfreq(n_fft, 1.0 / sample_rate)
    valid = freqs > 20.0
    pc = np.zeros(freqs.shape, dtype=int)
    with np.errstate(divide="ignore"):
        midi = 69 + 12 * np.log2(np.where(valid, freqs, 1.0) / 440.0)
    pc[valid] = np.rint(midi[valid]).astype(int) % 12

    window = np.hanning(n_fft)
    chroma = np.zeros(12)
    frames = 0
    for start in range(0, samples.size - n_fft + 1, hop):
        mag = np.abs(np.fft.rfft(samples[start : start + n_fft] * window))
        np.add.at(chroma, pc[valid], mag[valid])
        frames += 1
    if frames == 0:
        return chroma
    norm = np.linalg.norm(chroma)
    return chroma / norm if norm > 0 else chroma


@lru_cache(maxsize=1)
def _synthetic_dataset(variants: int = 18, seed: int = 0) -> tuple[np.ndarray, list[str]]:
    """Chroma features for each chord, rendered from the synth with added noise."""
    rng = np.random.default_rng(seed)
    features = []
    labels = []
    for chord in CHORDS:
        clean = chord_samples(chord["frets"], duration=1.4)
        for _ in range(variants):
            gain = rng.uniform(0.6, 1.0)
            noise = rng.normal(0, 0.012, clean.shape).astype(np.float32)
            features.append(extract_chroma(clean * gain + noise, SAMPLE_RATE))
            labels.append(chord["id"])
    return np.array(features), labels


# Weight of the learned classifier vs the exact-template prior when blending.
_CLASSIFIER_WEIGHT = 0.5
# One real recording counts as this many synthetic ones when training.
USER_SAMPLE_WEIGHT = 5.0


class Recognizer:
    def __init__(self):
        self.labels: list[str] = []
        self._templates: np.ndarray | None = None
        self._centroids: np.ndarray | None = None
        self._model = None
        self.n_user_samples = 0

    def train(self, user_X=None, user_y=None) -> "Recognizer":
        """Fit on synthetic chroma, plus the learner's own labelled chroma if given."""
        X, y = _synthetic_dataset()
        y = list(y)
        weights = np.ones(len(y))
        known = {c["id"] for c in CHORDS}
        if user_X is not None and len(user_X):
            keep = [i for i, label in enumerate(user_y) if label in known]
            X = np.vstack([X, np.asarray(user_X, dtype=float)[keep]])
            y += [user_y[i] for i in keep]
            weights = np.concatenate([weights, np.full(len(keep), USER_SAMPLE_WEIGHT)])
            self.n_user_samples = len(keep)
        self.labels = [c["id"] for c in CHORDS]
        self._templates = np.array([chord_template(c) for c in CHORDS])
        self._model = _new_classifier()
        if self._model is not None:
            self._model.fit(X, y, logisticregression__sample_weight=weights)
        else:
            y_arr = np.array(y)
            self._centroids = np.array(
                [np.average(X[y_arr == c], axis=0, weights=weights[y_arr == c]) for c in self.labels]
            )
        return self

    def _classifier_probs(self, chroma: np.ndarray) -> np.ndarray:
        """Classifier probabilities aligned to ``self.labels`` order."""
        if self._model is not None:
            raw = self._model.predict_proba([chroma])[0]
            order = {label: i for i, label in enumerate(self._model.classes_)}
            return np.array([raw[order[label]] for label in self.labels])
        sims = self._centroids @ chroma / (
            np.linalg.norm(self._centroids, axis=1) * (np.linalg.norm(chroma) + 1e-9) + 1e-9
        )
        return _softmax(sims * 8.0)

    def predict(self, chroma: np.ndarray) -> tuple[str, float]:
        """Return (chord_id, confidence 0..1) for a chroma vector.

        Blends the learned classifier with cosine similarity to each chord's
        exact pitch-class template, so single-note-apart chords stay separable.
        """
        if self._templates is None:
            self.train()
        classifier = self._classifier_probs(chroma)
        template = _softmax(self._templates @ chroma * 6.0)
        combined = _CLASSIFIER_WEIGHT * classifier + (1 - _CLASSIFIER_WEIGHT) * template
        idx = int(np.argmax(combined))
        return self.labels[idx], float(combined[idx])

    def predict_samples(self, samples: np.ndarray, sample_rate: int) -> tuple[str, float]:
        return self.predict(extract_chroma(samples, sample_rate))

    @property
    def backend(self) -> str:
        base = "sklearn" if self._model is not None else "nearest-centroid"
        return f"{base}+template"


def _softmax(x: np.ndarray) -> np.ndarray:
    e = np.exp(x - np.max(x))
    return e / e.sum()


_recognizer: Recognizer | None = None


def get_recognizer() -> Recognizer:
    """Lazily train and cache one recognizer for the process."""
    global _recognizer
    if _recognizer is None:
        _recognizer = Recognizer().train()
    return _recognizer


def retrain(user_X=None, user_y=None) -> Recognizer:
    """Replace the shared recognizer with one trained on the learner's recordings too."""
    global _recognizer
    _recognizer = Recognizer().train(user_X, user_y)
    return _recognizer


def evaluate_personal(user_X, user_y, folds: int = 5) -> dict:
    """Accuracy on the learner's real recordings: synthetic-only vs personalised.

    The personalised score uses k-fold cross-validation, so every clip is
    judged by a model that never saw it during training.
    """
    user_X = np.asarray(user_X, dtype=float)
    n = len(user_y)
    if n < 2:
        return {"n": n, "baseline": None, "personal": None}
    base = get_baseline()
    baseline_hits = sum(base.predict(x)[0] == label for x, label in zip(user_X, user_y))
    k = min(folds, n)
    order = np.random.default_rng(0).permutation(n)
    personal_hits = 0
    for f in range(k):
        test = order[f::k]
        train = np.setdiff1d(order, test)
        model = Recognizer().train(user_X[train], [user_y[i] for i in train])
        personal_hits += sum(model.predict(user_X[i])[0] == user_y[i] for i in test)
    return {"n": n, "baseline": baseline_hits / n, "personal": personal_hits / n}


_baseline: Recognizer | None = None
_baseline_lock = threading.Lock()


def get_baseline() -> Recognizer:
    """The synthetic-only model, trained once. Safe to call from any thread."""
    global _baseline
    with _baseline_lock:
        if _baseline is None:
            _baseline = Recognizer().train()
        return _baseline
