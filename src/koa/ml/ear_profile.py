"""Loads the learner's calibration recordings into the shared chord recogniser."""

from collections import OrderedDict

from koa import db
from koa.ml import recognition

MIN_SAMPLES = 4  # below this, personalising isn't worth it


def calibration_data() -> tuple[list, list[str]]:
    samples = db.get_ear_samples("calibration")
    return [s["chroma"] for s in samples], [s["chord"] for s in samples]


# One recogniser per progress database, so with accounts each person's mic
# checks use their own calibration. Kept small: least recently used drop out
# and are rebuilt (in well under a second) on their next mic check.
_CACHE_SIZE = 64
_cache: "OrderedDict[str, recognition.Recognizer]" = OrderedDict()


def _build() -> recognition.Recognizer:
    X, y = calibration_data()
    if len(y) >= MIN_SAMPLES:
        return recognition.Recognizer().train(X, y)
    return recognition.get_baseline()


def apply() -> recognition.Recognizer:
    """Retrain the current person's recogniser on synthetic + calibration data (if enough)."""
    key = str(db.db_path())
    _cache[key] = _build()
    _cache.move_to_end(key)
    while len(_cache) > _CACHE_SIZE:
        _cache.popitem(last=False)
    return _cache[key]


def recognizer() -> recognition.Recognizer:
    """The current person's recogniser, built on first use."""
    key = str(db.db_path())
    if key in _cache:
        _cache.move_to_end(key)
        return _cache[key]
    return apply()


def report() -> dict:
    """Cross-validated accuracy on the learner's own recordings."""
    X, y = calibration_data()
    result = recognition.evaluate_personal(X, y)
    result["chords"] = sorted(set(y))
    return result
