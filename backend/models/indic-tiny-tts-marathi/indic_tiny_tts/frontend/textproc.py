"""Torch-free text side of the release runtimes: raw text -> chunks -> token ids, and 16-bit WAV writing.

Shared by the PyTorch runtime (`tts.infer.TinyTTS`) and the ONNX runtime (`tts.export.onnx_infer.TinyTTSOnnx`) so
both read exactly the same characters. Needs only the stdlib, numpy and `textnorm`. English models first run the
stdlib-only English pre-pass `tts.frontend.en_infer.normalize_en` (abbreviations, letters, URLs, currency, dates). A class using
`TextFrontendMixin` must set `self.lang`, `self.tokenizer` (tts.frontend.tokenizer.Tokenizer) and `self.sample_rate`.
"""
from __future__ import annotations

import re
import warnings
import wave
from pathlib import Path

import numpy as np

from indic_tiny_tts import textnorm
from indic_tiny_tts.frontend.en_infer import normalize_en

# config.json "frontend": which cleaner and Latin reading this model's text goes through.
# No key (every folder released before 0.3.0) = the dataset cleaner, byte for byte as before.
FRONTEND_CLEANERS = ("dataset", "inference", "en-prepass+dataset")
FRONTEND_LATIN_READINGS = ("translit", "latin-v1", "drop")
_LATIN_MODE = {"translit": "read", "latin-v1": "read", "drop": "drop"}  # -> normalize_for_inference(latin=...)
LEGACY_LATIN_READING = {"hi-latin-v1": ("latin-v1", ("hi",))}  # staged hi 0.2.0 config value
_warned: set = set()


def _warn_once(msg: str) -> None:
    if msg not in _warned:
        _warned.add(msg)
        warnings.warn(msg, stacklevel=4)


def validate_frontend(fe, lang: str):
    """A config "frontend" value -> None (no key: the dataset cleaner, as before 0.3.0) or a whitelisted dict with
    "cleaner" and "latin_reading" set (idempotent). Unknown cleaner -> warn once, "dataset"; unknown latin_reading
    -> warn once, "drop"; a missing latin_reading is "drop" (with the inference cleaner: warn once); "hi-latin-v1" (the staged hi 0.2.0 value) is
    "latin-v1" with cleaner "dataset" unless set (hi only; elsewhere warn once, "drop"); "latin-v1" on en is
    ignored with a warning. inference_version / latin_reader_version are informational (a mismatch with this
    runtime warns once, never fails). Not a dict -> warn once, None."""
    if fe is None:
        return None
    if not isinstance(fe, dict):
        _warn_once(f"config 'frontend' must be a JSON object, got {type(fe).__name__}; using the dataset cleaner")
        return None
    out = dict(fe)
    reading = out.get("latin_reading")
    if reading in LEGACY_LATIN_READING:
        new, langs = LEGACY_LATIN_READING[reading]
        if lang in langs:
            reading = new
        else:
            _warn_once(f"frontend latin_reading {reading!r} is for {'/'.join(langs)} only; {lang!r} uses 'drop'")
            reading = "drop"
    cleaner = out.get("cleaner", "dataset")
    if cleaner not in FRONTEND_CLEANERS:
        _warn_once(f"unknown frontend cleaner {cleaner!r} (known: {FRONTEND_CLEANERS}); using 'dataset'")
        cleaner = "dataset"
    if lang != "en" and cleaner == "en-prepass+dataset":
        _warn_once(f"frontend cleaner 'en-prepass+dataset' is for English models; {lang!r} uses 'dataset'")
        cleaner = "dataset"
    if reading is None:
        if lang != "en" and cleaner == "inference":
            _warn_once("frontend cleaner 'inference' without latin_reading: Latin is dropped (set latin_reading "
                       "'translit' or 'latin-v1' to read it)")
        reading = "drop"
    elif reading not in FRONTEND_LATIN_READINGS:
        _warn_once(f"unknown frontend latin_reading {reading!r} (known: {FRONTEND_LATIN_READINGS}); using 'drop'")
        reading = "drop"
    if lang == "en" and reading == "latin-v1":
        _warn_once("frontend latin_reading 'latin-v1' is for Indic models; ignored for en")
    if lang != "en" and cleaner == "dataset" and reading == "translit":
        _warn_once(f"frontend latin_reading {reading!r} needs cleaner 'inference'; the dataset cleaner drops Latin")
    out["cleaner"], out["latin_reading"] = cleaner, reading
    if lang != "en" and cleaner == "inference":
        want = out.get("inference_version")
        if want is not None and want != textnorm.INFERENCE_VERSION:
            _warn_once(f"frontend inference_version {want!r} != this runtime's {textnorm.INFERENCE_VERSION!r}")
        want = out.get("latin_reader_version")
        if want is not None and reading == "translit" and want != textnorm.LATIN_READER_VERSION:
            _warn_once(f"frontend latin_reader_version {want!r} != this runtime's {textnorm.LATIN_READER_VERSION!r}")
    return out


_SENTENCE_END = re.compile(r"(?<=[।?!.])\s+")
_MAX_CHUNK = 250  # characters; longer sentences are split at commas
MIN_FRAMES = 2  # a chunk shorter than this many mel frames is skipped (the vocoder's ISTFT needs >= 2)
SPEED_RANGE = (0.25, 4.0)


def check_speed(speed) -> float:
    """speed (> 1 talks faster) as a float, or ValueError outside SPEED_RANGE."""
    s = float(speed)
    if not SPEED_RANGE[0] <= s <= SPEED_RANGE[1]:
        raise ValueError(f"speed must be between {SPEED_RANGE[0]} and {SPEED_RANGE[1]}, got {speed!r}")
    return s


class TextFrontendMixin:
    # ------------------------------------------------------------------ text
    def _frontend(self):
        """The "frontend" in use: set_frontend() override > config.json "frontend" > None."""
        fe = getattr(self, "_frontend_override", None)
        return fe if fe is not None else (getattr(self, "config", None) or {}).get("frontend")

    def set_frontend(self, fe: dict | None) -> None:
        """Override config.json "frontend" for this instance (A/B tests, QA); None goes back to the config."""
        if fe is not None and not isinstance(fe, dict):
            raise TypeError(f"frontend must be a dict or None, got {type(fe).__name__}")
        self._frontend_override = validate_frontend(fe, self.lang)

    def normalize(self, text: str) -> str:
        """Raw text -> the exact character string the model reads (numbers spelled out, unknown symbols handled)."""
        fe = validate_frontend(self._frontend(), self.lang)
        if self.lang == "en":  # the English character model: corpus conventions first ("Dr." -> "Doctor", "B J P")
            norm = textnorm.text_for_chars(normalize_en(text), self.lang)
        elif fe is None or fe["cleaner"] == "dataset":
            if fe is not None and fe["latin_reading"] == "latin-v1":  # = the staged hi 0.2.0 order, byte for byte
                lv1 = textnorm.latin_v1
                norm = lv1.read_latin(textnorm.text_for_chars(lv1.strip_ordinal_suffixes(text), self.lang), self.lang)
            else:
                norm = textnorm.text_for_chars(text, self.lang)  # the dataset cleaner: Latin dropped (pre-0.3.0)
        else:  # "inference": every number read; Latin read in native script ("translit" / "latin-v1") or dropped
            reading = fe["latin_reading"]
            norm = textnorm.normalize_for_inference(text, self.lang, latin=_LATIN_MODE[reading],
                                                   reading=reading if reading != "drop" else "translit").text
        # vocabulary fit (textnorm.latin.fit_vocab): known chars kept, `PAUSE_LIKE` chars -> a pause the model knows,
        # anything else -> space; the same function the Latin reader uses, so its output is a fixpoint here (A7)
        out, dropped = textnorm.fit_vocab(norm, textnorm.vocab_of(self.tokenizer.symbols))
        if dropped:
            warnings.warn(f"unsupported characters skipped: {''.join(dropped)!r} "
                          f"(this model reads {'Latin' if self.lang == 'en' else self.lang} script only)", stacklevel=3)
        return out

    def _chunks(self, norm: str) -> list[str]:
        chunks = []
        for sent in _SENTENCE_END.split(norm):
            while len(sent) > _MAX_CHUNK:
                cut = sent.rfind(",", 0, _MAX_CHUNK)
                cut = cut + 1 if cut > 0 else sent.rfind(" ", 0, _MAX_CHUNK)
                if cut <= 0:
                    cut = _MAX_CHUNK
                chunks.append(sent[:cut].strip())
                sent = sent[cut:].strip()
            chunks.append(sent.strip())
        return [c for c in chunks if any(ch.isalpha() for ch in c)]

    def _ids(self, chunk: str) -> list[int]:
        ids = [self.tokenizer.id["c:" + ch] for ch in chunk]
        if self.tokenizer.add_blank:  # Matcha convention: blank (id 0) between and around every symbol
            out = [0] * (2 * len(ids) + 1)
            out[1::2] = ids
            ids = out
        return ids

    # ------------------------------------------------------------------ audio files
    def save_wav(self, wav: np.ndarray, path: str | Path) -> None:
        """16-bit PCM WAV via the standard library (no soundfile needed)."""
        pcm = (np.clip(wav, -1.0, 1.0) * 32767.0).astype("<i2")
        with wave.open(str(path), "wb") as fh:
            fh.setnchannels(1)
            fh.setsampwidth(2)
            fh.setframerate(self.sample_rate)
            fh.writeframes(pcm.tobytes())

    def tts_to_file(self, text: str, path: str | Path, **kw) -> Path:
        self.save_wav(self.synthesize(text, **kw), path)
        return Path(path)
