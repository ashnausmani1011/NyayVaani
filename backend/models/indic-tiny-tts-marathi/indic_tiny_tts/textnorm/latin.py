"""textnorm.latin: the public Latin reader (Latin words in Indic text read in the native script).

Stdlib only. ``import textnorm`` does not import this module; its public names are lazy exports of the package
``__getattr__`` (``textnorm.spoken_form``, ``textnorm.SpokenForm`` ...). ``vocab_of`` / ``fit_vocab`` /
``PAUSE_LIKE`` are defined in ``textnorm.inference`` (it ships in every released runtime) and re-exported here:
``textnorm.latin.fit_vocab is textnorm.inference.fit_vocab``.

``spoken_form(text, lang)`` returns two strings for code-mixed Indic text:

``label_text`` (the ASR label, A2)
    ``translit`` (vendored translit-1.2, ``textnorm._translit``) applied per whitespace token on the NFC /
    whitespace-normalised input: native bytes, punctuation and whitespace are untouched, nothing is padded and no
    textnorm rule runs on it. Standalone digits stay raw (the ASR label normaliser reads them); a token that glues digits
    to Latin (``4G``, ``COVID-19``) is read by us (digit runs by ``textnorm.cardinal``, Latin runs by translit).
    URLs / e-mails get a spoken reading (``url_read``). Overrides replace a token or a run in both strings.
``tts_text`` (what a released character model reads, A7)
    The same translit readings substituted into the raw text (acronyms as space-separated letter names, dotted
    initials spaced, a space only where the neighbour is not a native letter or mark), then
    ``normalize_for_inference(latin="drop")`` (numbers, symbols, punctuation) and ``fit_vocab``. Latin that is
    part of a number (``Rs``/``INR`` before an amount, ``lakh``/``crore``/``cr`` after one, ``x`` between numbers)
    is left for the cleaner, which reads it; ``am``/``pm`` after a number are spelled; ``st``/``nd``/``rd``/``th``
    glued to a number are left out (the cardinal is read, as drop mode does).

``strict=True`` (default) raises ``SpokenFormError`` when anything would be lost silently: symbols / emoji and
leftover Latin (``reason="dropped_span"``), an out-of-vocabulary letter (``"oov_char"``) or a sign / range /
fraction separator next to a number that the vocabulary cannot say (``"meaning_dropped"``). Punctuation that is
mapped or removed never raises (``punct_fitted``, ``removed_chars``). ``strict=False`` flags instead.

``reading`` selects the TTS-side reader: ``"translit"`` (above) or ``"latin-v1"`` (latin-read-v1.1:
``textnorm.latin_v1.read_latin``, a lexicon-free letter-to-sound reader). With ``"latin-v1"``, ``tts_text`` =
``fit_vocab(read_latin(normalize_for_inference(strip_ordinal_suffixes(S'), latin="keep").text))`` where ``S'`` is
the input with override spans replaced by their reading; every non-number span gets ``tts_reader="latin-v1"`` and
its context-free ``read_latin`` reading as ``tts`` (spans of a caller's ``overrides`` keep the override; translit's
own lexicon overrides do not apply to this reader); flag ``latin_v1_read``.
Labels, span kinds and span labels are the translit ones in every reading.
"""
from __future__ import annotations

import os
import re
import unicodedata
import warnings
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from functools import lru_cache

from . import _inference_tables as _T
from . import _lexsrc
from . import inference as _inf
from . import numbers as _N
from ._translit import core as _tc
from ._translit.letters import LETTERS as _TL_LETTERS
from .core import NORMALIZATION_VERSION, nfc_whitespace
from .inference import INFERENCE_VERSION, PAUSE_LIKE, fit_vocab, normalize_for_inference, vocab_of

__all__ = [
    "LATIN_READER_VERSION", "PAUSE_LIKE", "READINGS", "READ_LANGS", "SPAN_KINDS", "SPOKEN_FLAGS", "Span",
    "SpokenForm", "SpokenFormError", "fit_vocab", "label_unsupported_status", "spoken_form", "vocab_of",
]

LATIN_READER_VERSION = "latin-read-1.0"
READ_LANGS = ("as", "bn", "gu", "hi", "kn", "ml", "mr", "or", "pa", "ta", "te")  # == _translit.SUPPORTED_LANGS
READINGS = ("translit", "latin-v1")
_AVAILABLE_READINGS = READINGS  # "latin-v1": textnorm.latin_v1 (latin-read-v1.1)
#: A6 span kinds
SPAN_KINDS = ("lexicon", "letters", "expand", "rules", "override", "number", "url", "mixed")
#: every flag ``SpokenForm.flags`` can hold
SPOKEN_FLAGS = (
    "lexicon_used", "letters_used", "override_used", "expand_used", "latin_rules_fallback", "latin_v1_read",
    "number_read", "url_read", "label_unsupported", "punct_fitted", "meaning_dropped", "latin_dropped",
    "symbol_dropped", "oov_char",
)
ERROR_REASONS = ("dropped_span", "oov_char", "meaning_dropped", "bad_lang", "lexicon_missing")

assert set(READ_LANGS) == set(_tc.SUPPORTED_LANGS)


class SpokenFormError(ValueError):
    """``spoken_form`` refused the input. ``.reason`` is one of ``ERROR_REASONS``; ``.items`` holds the
    offending pieces."""

    def __init__(self, reason: str, msg: str, items=()):
        if reason not in ERROR_REASONS:
            raise ValueError(f"unknown SpokenFormError reason {reason!r}")
        super().__init__(f"{reason}: {msg}")
        self.reason = reason
        self._msg = msg
        self.items = tuple(items)

    def __reduce__(self):  # picklable across processes (ProcessPoolExecutor / multiprocessing workers)
        return type(self), (self.reason, self._msg, self.items)


@dataclass(frozen=True)
class Span:
    """One read piece of the input. ``start``/``end`` are offsets into ``nfc_whitespace(text)``."""

    src: str
    start: int
    end: int
    kind: str
    tts: str
    label: str
    tts_reader: str = "translit"

    def as_dict(self) -> dict:
        return {"src": self.src, "start": self.start, "end": self.end, "kind": self.kind, "tts": self.tts,
                "label": self.label, "tts_reader": self.tts_reader}


@dataclass(frozen=True)
class SpokenForm:
    tts_text: str
    label_text: str
    spans: tuple = ()
    flags: frozenset = frozenset()
    dropped_spans: tuple = ()
    removed_chars: tuple = ()
    versions: dict = field(default_factory=dict)


# ------------------------------------------------------------------ small helpers

_DIGITS = _N.DIGIT_CHARS
_DIGIT_SET = frozenset(_DIGITS)
_D = re.escape(_DIGITS)
_MINUS = _inf._c(0x2212)
#: a number in a Latin-free token: digit runs joined by single separators, with a sign typed before it
_NUMBER_RE = re.compile(rf"(?:(?<![\w])[-{_MINUS}])?[{_D}]+(?:[.,:/\-{_MINUS}][{_D}]+)*")
_SEP_IN_NUMBER_RE = re.compile(rf"[{_D}][.,:/][{_D}]")
#: separators whose loss next to a number changes the meaning (sign, range, fraction / date)
_MEANING_CHARS = frozenset("-/" + _MINUS)
#: a range / list of two numbers that ``_NUMBER_RE`` does not join: a spaced or en / em dash separator, or an
#: ``am`` / ``pm`` before it (``5 - 10``, ``5–10``, ``9am-5pm``)
_RANGE_SEPS = "-/" + _MINUS + _inf._c(0x2013, 0x2014)
_RANGE_RE = re.compile(rf"(?<![{_D}\w])[{_D}]+(?:\s*[ap]\.?m\.?)?\s*[{re.escape(_RANGE_SEPS)}]\s*[{_D}]+", re.I)
_AMPM_RE = re.compile(r"[ap]\.?m\.?", re.I)
_LATIN_ANY = re.compile(rf"[{_inf._LATIN_INF}]")
#: a digit run or a translit Latin run (letters with internal apostrophes)
_MIXED_PART_RE = re.compile(rf"[{_D}]+|{_tc._LATIN_RUN.pattern}")
_ZWJ = _inf._ZWJ
_DEGREE = _inf._DEGREE
#: currency signs the cleaner reads as words (``_CUR_PREFIX_RE`` / ``_CUR_SUFFIX_RE``); other Sc signs are lost
_READ_CURRENCY = frozenset("$" + _inf._RUPEE_SIGN + _inf._TAKA_SIGN + _inf._GU_RUPEE_SIGN + _inf._TA_RUPEE_SIGN)
#: symbols the cleaner reads as words (not "fitted" punctuation)
_READ_SYMBOLS = frozenset("%+&@/" + _inf._c(0x00D7) + _DEGREE) | _READ_CURRENCY

_warned_no_vocab = False
_warned_mismatch: set = set()


def _warn_label_mismatch(tok: str, lang: str) -> None:
    """The reader's walk and ``translit`` disagree on a word (a bug, not expected): warn once per (word, lang)."""
    if (tok, lang) not in _warned_mismatch:
        _warned_mismatch.add((tok, lang))
        warnings.warn(f"textnorm.latin: reader label of {tok!r} ({lang}) differs from translit; the label uses "
                      "translit, tts keeps the reader's reading", RuntimeWarning, stacklevel=4)


@lru_cache(maxsize=4096)
def _alone(piece: str, lang: str) -> str:
    """Context-free reading of a span (``Span.tts`` of numbers and mixed tokens)."""
    return normalize_for_inference(piece, lang).text


@lru_cache(maxsize=4096)
def _alone_result(piece: str, lang: str) -> tuple:
    r = normalize_for_inference(piece, lang)
    return r.text, tuple(r.flags)


def _is_native(ch: str) -> bool:
    """A letter or mark that is not Latin (the neighbour test of the padding rule)."""
    return (unicodedata.category(ch)[0] in "LM" or ch in _inf._NEW_INDIC_LETTERS) and not _LATIN_ANY.match(ch)


def _spaced_letters(word: str, lang: str) -> str:
    table = _TL_LETTERS[lang]
    return " ".join(table[ord(c) - 97] for c in word if "a" <= c <= "z")


def _tts_of(native: str, key: str, lang: str) -> str:
    """The TTS form of a reading: letter names space-separated when the reading is the word spelled (A3)."""
    letters = key.replace("'", "")
    if len(letters) > 1 and letters.isascii() and letters.isalpha() and native == _tc.spell_letters(letters, lang):
        return _spaced_letters(letters, lang)
    return native


def _digit_words(run: str, lang: str) -> str:
    """A digit run inside a Latin token (A4: ``4G`` -> four, ``MP3`` -> three): a cardinal, digit by digit when it
    has a leading zero or more than ``MAX_CARDINAL_DIGITS`` digits."""
    ascii_ = _N._ascii(run)
    if len(ascii_) > _N.MAX_CARDINAL_DIGITS or (len(ascii_) > 1 and ascii_[0] == "0"):
        return _N.read_digits(run, lang)
    return _N.cardinal(int(ascii_), lang)


def _fold(tok: str):
    """translit's accent fold (``_ascii_latin``, per character) and, for each folded character, the index of its
    source character in ``tok`` (None when ``tok`` is ASCII: the identity)."""
    if tok.isascii():
        return tok, None
    pieces = [_tc._ascii_latin(ch) for ch in tok]
    return "".join(pieces), [i for i, p in enumerate(pieces) for _ in p]


def _check_overrides(overrides) -> dict:
    if not overrides:
        return {}
    if not isinstance(overrides, Mapping):
        raise TypeError("overrides must be a mapping {latin: native text or '@letters'}")
    out = {}
    for key, value in overrides.items():
        if not isinstance(key, str) or not key or not isinstance(value, str):
            raise TypeError(f"overrides: bad entry {key!r}: {value!r}")
        if value != "@letters":
            value = unicodedata.normalize("NFC", value)
            if _LATIN_ANY.search(value) or any(ch.isdigit() or ch in _DIGIT_SET for ch in value):
                raise ValueError(f"overrides[{key!r}] = {value!r}: a value is native text or '@letters' "
                                 "(no Latin letters or digits)")
        out[key] = value
    return out


def _lookup(ov: dict, key: str):
    """Override for ``key``: the exact key, then the lower-cased key."""
    if not ov:
        return None
    hit = ov.get(key)
    return ov.get(key.lower()) if hit is None else hit


def _override_reading(value: str, run: str, lang: str):
    """(label, tts) of an override value."""
    if value == "@letters":
        letters = _tc._ascii_latin(run).lower()
        return _tc.spell_letters(letters, lang), _spaced_letters(letters, lang)
    return value, value


def _run(run: str, lang: str, ov: dict):
    """(label, tts, kind) of one Latin run (letters and internal apostrophes), exactly as ``translit``'s
    ``_word`` reads it, plus the A6 kind from the lexicon source column (``_lexsrc``)."""
    v = _lookup(ov, run)
    if v is not None:
        return (*_override_reading(v, run, lang), "override")
    w = run.lower()
    hit = _tc.load_lexicon(lang).get(w)
    if hit is not None:
        return hit, _tts_of(hit, w, lang), _lexsrc.kind_of(w, lang) or "lexicon"
    hit, how = _tc._miss(w, lang)
    bare = w.replace("'", "")
    if how == "lexicon":
        kind = _lexsrc.kind_of(bare, lang) or "lexicon"
    else:
        kind = "letters" if how == "letters" else "rules"
    return hit, _tts_of(hit, bare, lang), kind


# ------------------------------------------------------------------ Latin bound to a number

#: am/pm after a number, with or without dots ("10am", "10:30 p.m.")
_AMPM_RE = re.compile(rf"(?<=[{_D}])\s*([AaPp])\.?\s?([Mm])\.?(?![A-Za-z])")
#: English ordinal suffix glued to a number ("2nd", "21st")
_ORDINAL_RE = re.compile(rf"(?<=[{_D}])(st|nd|rd|th)(?![A-Za-z])", re.I)
#: a Latin scale word after a number (the cleaner's ``_LATIN_SCALE_RE`` as it sees the text after its
#: alphanumeric split, so ``5lakh`` counts too)
_SCALE_RE = re.compile(rf"(?<=[{_D}])\s*(?:(thousands?|lakhs?|lacs?|crores?|millions?|billions?)|(crs?))(?!\w)", re.I)


def _bound(S: str) -> tuple:
    """Latin that belongs to a number, by offset in ``S``: ``{offset: role}`` and the classes seen.
    ``keep`` = left raw for the cleaner, which reads it (currency ``Rs``/``INR``, scale words, ``x`` between
    numbers); ``ampm`` = spelled; ``ordinal`` = left out of ``tts``."""
    roles, seen = {}, set()

    def mark(s: int, e: int, role: str, name: str):
        for i in range(s, e):
            if "A" <= S[i] <= "Z" or "a" <= S[i] <= "z":
                roles[i] = role
        seen.add(name)

    for m in _inf._CUR_PREFIX_RE.finditer(S):
        if m.group("cur").strip().rstrip(".") in ("Rs", "INR"):
            mark(*m.span("cur"), "keep", "currency")
    for m in _SCALE_RE.finditer(S):
        g = 1 if m.group(1) else 2
        mark(*m.span(g), "keep", "scale" if g == 1 else "scale_abbr")
    for m in _inf._BY_SIGN_RE.finditer(S):
        mark(*m.span(), "keep", "by")
    for m in _AMPM_RE.finditer(S):
        mark(m.start(1), m.end(2), "ampm", "ampm")
    for m in _ORDINAL_RE.finditer(S):
        mark(*m.span(1), "ordinal", "ordinal")
    return roles, seen


#: bound classes whose label (translit of the Latin, digits raw) asrnorm would read wrongly or not at all
_UNSUPPORTED_BOUND = frozenset({"currency", "scale_abbr", "by", "ampm", "ordinal"})


class _Reader:
    """Reads one input (one call of ``spoken_form``); collects the spans and the span kinds."""

    _URL_SEPS = {".": "dot", "@": "at", "/": "slash", "-": "dash", "_": "underscore", ":": "colon"}

    def __init__(self, S: str, lang: str, ov: dict):
        self.S, self.lang, self.ov = S, lang, ov
        self.roles, seen = _bound(S)
        self.spans: list = []
        self.kinds: set = set()
        self.label_unsupported = bool(seen & _UNSUPPORTED_BOUND)

    def _span(self, start: int, end: int, kind: str, tts: str, label: str):
        self.kinds.add(kind)
        self.spans.append(Span(self.S[start:end], start, end, kind, tts, label))

    @staticmethod
    def _offsets(base: int, index, n: int):
        """folded index -> offset in S (``index`` from ``_fold``; ``n`` = len of the source token)."""
        if index is None:
            return lambda i: base + i
        return lambda i: base + (index[i] if i < len(index) else n)

    def word_piece(self, tok: str, base: int):
        """(label, tts) of a digit-free token that holds Latin, at offset ``base`` of ``S``. Without overrides the
        label is what ``translit(tok)`` returns (the same lookups in the same order)."""
        lang, ov = self.lang, self.ov
        v = _lookup(ov, tok)
        if v is not None:
            label, tts = _override_reading(v, tok, lang)
            self._span(base, base + len(tok), "override", tts, label)
            return label, tts
        hit = _tc.load_lexicon(lang).get(tok)
        bound = any(base + i in self.roles for i in range(len(tok)))
        if hit is not None and not bound:  # translit's fast path: the whole token is a lexicon key
            tts = _tts_of(hit, tok, lang)
            self._span(base, base + len(tok), _lexsrc.kind_of(tok, lang) or "lexicon", tts, hit)
            return hit, tts
        f, index = _fold(tok)
        if not _tc._HAS_LATIN.search(f):
            return f, f
        at = self._offsets(base, index, len(tok))
        m = _tc._GLOSS.match(f)
        if m:  # translit-1.1 gloss rule: Latin glued to native text (phoneல, SMSसे, fileఫైల్)
            g = 1 if m.group(1) else 4
            lab, tts, kind = _run(m.group(g), lang, ov)
            native = m.group(2) if g == 1 else m.group(3)
            self._span(at(m.start(g)), at(m.end(g) - 1) + 1, kind, tts, lab)
            if lab == native:
                return native, native
            return (lab + native, tts + native) if g == 1 else (native + lab, native + tts)
        dotted = [d.span(1) for d in _inf._DOTTED_RE.finditer(f)]
        out_l, out_t, pos, prev_role = [], [], 0, None
        for r in _tc._LATIN_RUN.finditer(f):
            s, e = r.span()
            between = f[pos:s]
            role = self.roles.get(at(s))
            lab, tts, kind = _run(r.group(0), lang, ov)
            if role == "keep":
                tts, kind = r.group(0), "number"
            elif role == "ampm":
                tts, kind = _spaced_letters(r.group(0).lower(), lang), "number"
            elif role == "ordinal":
                tts, kind = "", "number"
            out_l += [between, lab]
            in_dotted = any(a <= pos < b for a, b in dotted)  # the dot before this run is inside U.P.I
            if between == "." and (in_dotted or (role == "ampm" and prev_role == "ampm")):
                between = " "  # U.P.I -> letter names, spaced; a.m -> a m
            out_t += [between, tts]
            self._span(at(s), at(e - 1) + 1, kind, tts, lab)
            pos, prev_role = e, role
        out_l.append(f[pos:])
        out_t.append(f[pos:])
        return "".join(out_l), "".join(out_t)

    def mixed_piece(self, tok: str, base: int):
        """(label, tts) of a token that glues digits to Latin (4G, COVID-19, MP3, Rs250, 10am, 2nd)."""
        lang, ov = self.lang, self.ov
        v = _lookup(ov, tok)
        if v is not None:
            label, tts = _override_reading(v, tok, lang)
            self._span(base, base + len(tok), "override", tts, label)
            return label, tts
        f, index = _fold(tok)
        at = self._offsets(base, index, len(tok))
        parts = []  # (type, label, tts, role): type "d" digits, "l" Latin run, "o" other
        pos = 0
        for m in _MIXED_PART_RE.finditer(f):
            if m.start() > pos:
                parts.append(("o", f[pos:m.start()], f[pos:m.start()], None))
            raw = m.group(0)
            if raw[0] in _DIGIT_SET:
                parts.append(("d", _digit_words(raw, lang), raw, None))
            else:
                lab, tts, kind = _run(raw, lang, ov)
                role = self.roles.get(at(m.start()))
                if role is not None:
                    tts = {"keep": raw, "ampm": _spaced_letters(raw.lower(), lang), "ordinal": ""}[role]
                    kind = "number"
                self.kinds.add(kind)
                parts.append(("l", lab, tts, role))
            pos = m.end()
        if pos < len(f):
            parts.append(("o", f[pos:], f[pos:], None))
        out_l, out_t = [], []
        for i, (typ, lab, tts, role) in enumerate(parts):
            prev = parts[i - 1] if i else None
            if prev and {prev[0], typ} == {"d", "l"}:
                out_l.append(" ")
                latin = parts[i] if typ == "l" else prev
                if latin[3] != "keep" and latin[2]:  # a native reading next to raw digits
                    out_t.append(" ")
            elif (typ == "d" and prev and prev[0] == "o" and prev[2] == "-" and i >= 2 and parts[i - 2][0] == "l"
                  and parts[i - 2][3] is None):
                out_t[-1] = " "  # COVID-19 -> COVID 19 (the cleaner's alphanumeric split)
            elif typ == "d" and prev and prev[0] == "o" and _is_native(prev[1][-1]):
                out_l.append(" ")
            elif typ == "o" and prev and prev[0] == "d" and _is_native(lab[0]):
                out_l.append(" ")
            out_l.append(lab)
            out_t.append(tts)
        label, tts = "".join(out_l), "".join(out_t)
        if _SEP_IN_NUMBER_RE.search(f):
            self.label_unsupported = True  # 1.5GB, 10:30pm: the label reads the digit runs one by one
        self._span(base, base + len(tok), "mixed", _alone(tts, lang), label)
        return label, tts

    def url_piece(self, u: str, base: int):
        """(label, tts) of a URL or e-mail: scheme dropped, ``www`` spelled, separators said (dot, at, slash,
        dash, underscore, colon in translit's readings), words by translit, digit runs as numbers."""
        lang, ov = self.lang, self.ov
        body = re.sub(r"^https?://", "", u, flags=re.I)
        labels, ttss = [], []
        for m in re.finditer(rf"[A-Za-z]+|[{_D}]+|[^A-Za-z{_D}]", body):
            p = m.group(0)
            if p.isascii() and p.isalpha():
                if p.lower() == "www":
                    lab, tts = _tc.spell_letters("www", lang), _spaced_letters("www", lang)
                else:
                    lab, tts, kind = _run(p, lang, ov)
                    self.kinds.add(kind)
            elif p[0] in _DIGIT_SET:
                lab = tts = _digit_words(p, lang)
            elif p in self._URL_SEPS:
                lab, tts, _ = _run(self._URL_SEPS[p], lang, {})
            else:
                continue  # ? = & # % ~ + inside a URL are not spoken
            labels.append(lab)
            ttss.append(tts)
        label, tts = " ".join(labels), " ".join(ttss)
        self._span(base, base + len(u), "url", tts, label)
        self.label_unsupported = True
        return label, tts


def _pad(piece: str, S: str, start: int, end: int) -> str:
    """A space between an inserted reading and a neighbour that is a letter, mark or digit but not a native
    letter or mark (never next to native text: ``ऐपमें`` stays one word)."""
    if not piece:
        return piece
    before = S[start - 1] if start > 0 else ""
    after = S[end] if end < len(S) else ""
    if before and (before.isalnum() or unicodedata.category(before)[0] == "M") and not _is_native(before):
        piece = " " + piece
    if after and (after.isalnum() or unicodedata.category(after)[0] == "M") and not _is_native(after):
        piece = piece + " "
    return piece


# ------------------------------------------------------------------ strict pre-scan


def _symbols(S: str, lang: str, skip) -> list:
    """Characters the cleaner would remove without reading them: So/Sk/Co/Cn symbols and emoji (``©``, ``™``,
    ``°`` when the language has no degree word), variation selectors / keycaps / tag characters, a ZWJ inside an
    emoji sequence, and currency signs other than those read (``€``). Punctuation is never listed here."""
    keep = _T.PUNCT_OK.get(lang, "")
    degree = _inf._w("degree", lang)
    out = []
    for i, ch in enumerate(S):
        if skip(i) or (ch == _DEGREE and degree) or ch in keep or ch in _inf._NEW_INDIC_LETTERS:
            continue
        cp, cat = ord(ch), unicodedata.category(ch)
        if cat in ("So", "Sk", "Co", "Cn") or cp in _inf._STRIP_EMPTY or any(a <= cp <= b for a, b in _inf._EMOJI_RANGES):
            out.append(ch)
        elif cat == "Sc" and ch not in _READ_CURRENCY:
            out.append(ch)
        elif ch == _ZWJ:
            near = S[i - 1:i] + S[i + 1:i + 2]
            if any(unicodedata.category(c) in ("So", "Sk") or ord(c) in _inf._STRIP_EMPTY
                   or any(a <= ord(c) <= b for a, b in _inf._EMOJI_RANGES) for c in near):
                out.append(ch)
    return out


def _only_in_numbers(text: str, c: str) -> bool:
    """Every ``c`` in ``text`` touches a digit (``10:30``, ``1.5``, ``5-10``): read with the number, not fitted."""
    return all((i > 0 and text[i - 1] in _DIGIT_SET) or (i + 1 < len(text) and text[i + 1] in _DIGIT_SET)
               for i, ch in enumerate(text) if ch == c)


def _meaning_dropped(S: str, lang: str, vocab, skip) -> list:
    """Numbers whose sign / range / fraction separator would be lost: the cleaner reads it digit by digit
    (``5/10``), or keeps a ``-`` / ``−`` / ``/`` that the vocabulary lacks (te ``-5``, ``5-10``). Context-free:
    each number is read on its own."""
    out = []
    joined = []
    for m in _NUMBER_RE.finditer(S):
        src = m.group(0)
        if skip(m.start()) or not (_MEANING_CHARS & set(src)):
            continue
        joined.append(m.span())
        r = _alone_result(src, lang)
        lost = vocab is not None and any(c in _MEANING_CHARS and c not in vocab for c in r[0])
        if lost or "numeric_fallback" in r[1]:
            out.append(src)
    # spaced / dash ranges (``5 - 10``, ``5–10``, ``9am-5pm``): the numbers and the separator read alone (am / pm
    # left out); lost when the vocabulary fit removes the separator the cleaner kept (read as a word: kept)
    for m in _RANGE_RE.finditer(S):
        if skip(m.start()) or any(a <= m.start() and m.end() <= b for a, b in joined):
            continue
        text, flags = _alone_result(_AMPM_RE.sub("", m.group(0)), lang)
        seps = [c for c in text if c in _RANGE_SEPS]
        kept = text if vocab is None else fit_vocab(text, vocab)[0]
        if "numeric_fallback" in flags or (seps and sum(c in _RANGE_SEPS for c in kept) < len(seps)):
            out.append(m.group(0))
    return out


# ------------------------------------------------------------------ asrnorm drop classes (predicted)
# Mirror of the numeral classifier of the ASR label normaliser (asrnorm-1.1, the version released with
# translit-1.2): the digit tokens asrnorm cannot read (it drops the row). Code points, not pasted text. Pinned by a
# parity test against asrnorm's own output.

_ASR_UNVERIFIED_UNITS = {
    "mr": frozenset({74, 76}),
    "gu": frozenset({59, 60, 62, 66, 69}),
    "pa": frozenset({29, 31, 39, 45, 47, 59, 69, 73, 76, 89} | set(range(91, 100))),
    "as": frozenset({45, 46, 55, 65, 66, 75, 76}),
    "or": frozenset({35, 65, 69, 75}),
}
_ASR_HUNDRED_YEAR = frozenset({"hi", "bn", "mr"})
_ASR_DECIMAL_OK = frozenset({"en", "hi", "bn", "ta"})
_ASR_PRIORITY = ("phone_id", "time", "date", "range", "unit", "ordinal", "year", "decimal", "unverified", "other",
                 "leftover")
_ASR_QUOTES = "'\"" + _inf._c(0x2019, 0x201D, 0x2032, 0x2033)
_ASR_UNIT_AFTER_RE = re.compile(
    r"\s?(?:%|" + _DEGREE + "|[" + _ASR_QUOTES + r"]|km|kg|cm|mm|ml|mg|gm|kmph|mph|kb|mb|gb|tb|mhz|ghz|hz|ft|lbs|"
    r"oz|rs\.?|inr|usd|sq)(?![A-Za-z])", re.I)
_ASR_CURRENCY_BEFORE_RE = re.compile(r"(?:[" + _inf._RUPEE_SIGN + "$" + _inf._c(0x20AC, 0x00A3, 0x00A5)
                                     + r"]|\b(?:rs|inr|usd)\.?)\s?$", re.I)
_ASR_TIME_WORDS = (  # numerals._TIME_WORD_RE
    (0x092C, 0x091C, 0x0947), (0x0935, 0x093E, 0x091C, 0x0924, 0x093E), (0x0935, 0x093E, 0x091C, 0x0932, 0x0947),
    (0x099F, 0x09BE), (0x099F, 0x09BE, 0x09AF, 0x09BC), (0x09AC, 0x099C, 0x09BE, 0x09A4),
    (0x0B2C, 0x0B3E, 0x0B1C, 0x0B3F), (0x0B1F, 0x0B3E), (0x0B18, 0x0B23, 0x0B4D, 0x0B1F, 0x0B3E),
    (0x0BAE, 0x0BA3, 0x0BBF), (0x0C17, 0x0C02, 0x0C1F, 0x0C15, 0x0C41),
    (0x0C17, 0x0C02, 0x0C1F, 0x0C32, 0x0C15, 0x0C41), (0x0A97, 0x0ABE, 0x0AB3, 0x0AC7),
    (0x0AB5, 0x0ABE, 0x0A97, 0x0ACD, 0x0AAF, 0x0AC7), (0x0A35, 0x0A1C, 0x0A47), (0x0C97, 0x0C82, 0x0C9F, 0x0CC6),
    (0x0D2E, 0x0D23, 0x0D3F),
)
_ASR_TIME_WORD_RE = re.compile(r"\s?(?:am|pm|a\.m|p\.m|o'clock|" + "|".join(_inf._c(*w) for w in _ASR_TIME_WORDS)
                               + r")(?!\w)", re.I)
_ASR_MONEY_WORDS = (  # numerals._MONEY_WORD_RE
    (0x0930, 0x0941, 0x092A, 0x092F, 0x0947), (0x0930, 0x0941, 0x092A, 0x092F, 0x093E),
    (0x0930, 0x0941, 0x092A, 0x090F), (0x099F, 0x09BE, 0x0995, 0x09BE), (0x0BB0, 0x0BC2, 0x0BAA, 0x0BBE, 0x0BAF, 0x0BCD),
    (0x0C30, 0x0C42, 0x0C2A, 0x0C3E, 0x0C2F, 0x0C32, 0x0C41), (0x0C30, 0x0C42, 0x0C2A, 0x0C3E, 0x0C2F, 0x0C3F),
    (0x0CB0, 0x0CC2, 0x0CAA, 0x0CBE, 0x0CAF, 0x0CBF), (0x0D30, 0x0D42, 0x0D2A),
    (0x0AB0, 0x0AC2, 0x0AAA, 0x0ABF, 0x0AAF, 0x0ABE), (0x0A30, 0x0A41, 0x0A2A, 0x0A0F),
    (0x0B1F, 0x0B19, 0x0B4D, 0x0B15, 0x0B3E),
)
_ASR_MONEY_WORD_RE = re.compile(r"\s?(?:" + "|".join(_inf._c(*w) for w in _ASR_MONEY_WORDS)
                                + r"|rupees?|dollars?)(?!\w)", re.I)
_ASR_TOKEN_RE = re.compile(r"\d+(?:[.,:/\-]\d+)*")
_ASR_PHONE_GROUPS_RE = re.compile(r"(?<!\d)\d{3,}(?: \d{3,})+(?!\d)")
_ASR_RANGE_RE = re.compile(r"\d+(?:\.\d+)?\s*[-" + _inf._c(0x2013, 0x2014) + r"]+\s*\d+")
_ASR_DATE_RE = re.compile(r"\d{1,4}([/.\-])\d{1,2}\1\d{1,4}")
_ASR_WESTERN_RE = re.compile(r"\d{1,3}(?:,\d{3})+")
_ASR_INDIAN_RE = re.compile(r"\d{1,2}(?:,\d{2})+,\d{3}")
_ASR_SIGN_MINUS = "-" + _inf._c(0x2212, 0x2013)


def _asr_verified(n: int, lang: str) -> bool:
    bad = _ASR_UNVERIFIED_UNITS.get(lang)
    if bad:
        crore, rest = divmod(n, 10 ** 7)
        lakh, rest = divmod(rest, 10 ** 5)
        thousand, rest = divmod(rest, 1000)
        hundred, rest = divmod(rest, 100)
        if {v for v in (crore, lakh, thousand, hundred, rest) if v} & bad:
            return False
    if lang == "te" and (1100 <= n <= 1199 or (n >= 100000 and n % 100000)):
        return False
    return True


def _asr_lm(ch: str) -> bool:
    return unicodedata.category(ch)[0] in "LM"


def _asr_classify(tok: str, text: str, start: int, end: int, lang: str) -> str:
    """asrnorm ``_classify`` + ``_expand``'s verification: a drop class, or ``"expanded"``."""
    # (asrnorm searches the whole prefix; only its last characters can match ``_ASR_CURRENCY_BEFORE_RE``)
    before, left = text[max(0, start - 8):start], (text[start - 1] if start else "")
    right = text[end] if end < len(text) else ""
    if left and (left == "+" or (left in _ASR_SIGN_MINUS and not (start > 1 and text[start - 2].isalnum()))):
        return "other"
    if _ASR_CURRENCY_BEFORE_RE.search(before) or _ASR_UNIT_AFTER_RE.match(text, end):
        return "unit"
    if ":" in tok:
        return "time"
    if "-" in tok:
        return "date" if _ASR_DATE_RE.fullmatch(tok) else "range"
    if "/" in tok:
        return "date"
    if tok.count(".") >= 2:
        return "date" if _ASR_DATE_RE.fullmatch(tok) else "other"
    if (right and _asr_lm(right)) or (left and _asr_lm(left)):
        return "ordinal"  # (asrnorm's English-ordinal branch is for en only, which is not a READ_LANG)
    if "." in tok:
        ip, fp = tok.split(".")
        if "," in ip:
            if not (_ASR_WESTERN_RE.fullmatch(ip) or _ASR_INDIAN_RE.fullmatch(ip)):
                return "other"
            ip = ip.replace(",", "")
        if len(fp) == 2 and int(ip) <= 24 and int(fp) <= 59:
            return "time"
        if len(fp) == 2 and _ASR_TIME_WORD_RE.match(text, end):
            return "time"
        if _ASR_MONEY_WORD_RE.match(text, end):
            return "unit"
        if not (1 <= len(fp) <= 3) or (len(ip) > 1 and ip[0] == "0"):
            return "other"
        if lang not in _ASR_DECIMAL_OK:
            return "decimal"
        return "expanded" if _asr_verified(int(ip), lang) else "unverified"
    if "," in tok:
        if _ASR_WESTERN_RE.fullmatch(tok) or _ASR_INDIAN_RE.fullmatch(tok):
            digits = tok.replace(",", "")
            if len(digits) > 7:
                return "phone_id"
            return "expanded" if _asr_verified(int(digits), lang) else "unverified"
        return "other"
    if len(tok) >= 8 or (len(tok) > 1 and tok[0] == "0"):
        return "phone_id"
    n = int(tok)
    if len(tok) == 4 and 1100 <= n <= 1999:
        if lang not in _ASR_HUNDRED_YEAR:
            return "year"
        high, low = divmod(n, 100)
        ok = _asr_verified(n, lang) and _asr_verified(high, lang) and (low == 0 or _asr_verified(low, lang))
        return "expanded" if ok else "unverified"
    return "expanded" if _asr_verified(n, lang) else "unverified"


def label_unsupported_status(label_text: str, lang: str) -> str:
    """Predicted asrnorm-1.1 ``num_status`` of ``label_text``: ``"none"``, ``"expanded"`` or
    ``"ambiguous:<class>"`` (asrnorm drops such a row). A mirror of asrnorm's numeral classes, so a
    prediction: asrnorm itself decides."""
    text = "".join(str(unicodedata.digit(c)) if unicodedata.category(c) == "Nd" and not c.isascii() else c
                   for c in label_text)
    if not any(c.isdigit() for c in text):
        if any(unicodedata.category(c) in ("No", "Nl") for c in text):
            return "ambiguous:leftover"
        return "none"
    classes = set()

    def cover(rx):  # span id per character (0 = none), so that "token inside a span" is O(1)
        ids = [0] * len(text)
        for k, m in enumerate(rx.finditer(text), 1):
            ids[m.start():m.end()] = [k] * (m.end() - m.start())
        return lambda s, e: ids[s] != 0 and ids[s] == ids[e - 1]

    in_phone, in_range = cover(_ASR_PHONE_GROUPS_RE), cover(_ASR_RANGE_RE)
    for m in _ASR_TOKEN_RE.finditer(text):
        s, e = m.span()
        tok = m.group(0)
        if in_phone(s, e):
            classes.add("phone_id")
        elif in_range(s, e) or ("-" in tok and not _ASR_DATE_RE.fullmatch(tok)):
            classes.add("range")
        else:
            classes.add(_asr_classify(tok, text, s, e, lang))
    amb = [c for c in _ASR_PRIORITY if c in classes]
    return "ambiguous:" + amb[0] if amb else "expanded"


# ------------------------------------------------------------------ API


def _versions(lang: str, reading: str) -> dict:
    return {"latin_reader": LATIN_READER_VERSION, "translit": _tc.TRANSLIT_VERSION,
            "lexicon_sha256": _lexsrc.lexicon_sha256(lang), "textnorm": NORMALIZATION_VERSION,
            "inference": INFERENCE_VERSION, "reading": reading,
            **({"latin_v1": _latin_v1_version()} if reading == "latin-v1" else {})}


def _latin_v1_version() -> str:
    from .latin_v1 import LATIN_V1_VERSION

    return LATIN_V1_VERSION


def _resolve_vocab(vocab, model_folder):
    if model_folder is not None:
        if vocab is not None:
            raise TypeError("pass vocab or model_folder, not both")
        return vocab_of(model_folder)
    if vocab is None:
        return None
    if isinstance(vocab, (str, os.PathLike, Mapping)):
        return vocab_of(vocab)
    return frozenset(vocab)


def _read(text: str, lang: str, overrides, vocab, reading: str, strict: bool):
    """(SpokenForm, the inner ``normalize_for_inference`` result of ``tts_text``)."""
    if lang not in READ_LANGS:
        raise SpokenFormError("bad_lang", f"lang {lang!r} is not one of {READ_LANGS}")
    if reading not in _AVAILABLE_READINGS:
        if reading in READINGS:
            raise ValueError(f"reading={reading!r} is not available in {LATIN_READER_VERSION} (it "
                             "lands with textnorm.latin_v1); use reading='translit'")
        raise ValueError(f"reading must be one of {READINGS}, got {reading!r}")
    if not isinstance(text, str):
        raise TypeError(f"text must be str, got {type(text).__name__}")
    try:
        _lexsrc.check_lexicon(lang)
    except _lexsrc.LexiconError as exc:
        raise SpokenFormError("lexicon_missing", str(exc)) from None
    ov = _check_overrides(overrides)
    S = nfc_whitespace(text)
    rd = _Reader(S, lang, ov)

    # URLs / e-mails and HTML tags are read (or removed) whole; everything else per whitespace token
    special = sorted(_inf._url_email_spans(S) + [(m.start(), m.end(), "tag") for m in _inf._HTML_TAG_RE.finditer(S)])
    cut = []
    for s, e, k in special:  # no overlaps (a tag inside a URL belongs to the URL)
        if not cut or s >= cut[-1][1]:
            cut.append((s, e, k))
    label_parts, tts_parts = [], []

    def plain(seg: str, base: int):
        pos = 0
        for m in re.finditer(r"\S+", seg):
            label_parts.append(seg[pos:m.start()])
            tts_parts.append(seg[pos:m.start()])
            tok, start = m.group(0), base + m.start()
            if not _tc._ANY_LATIN.search(tok):  # native / digits / punctuation: byte for byte
                label_parts.append(tok)
                tts_parts.append(tok)
                for n in _NUMBER_RE.finditer(tok):
                    rd._span(start + n.start(), start + n.end(), "number", _alone(n.group(0), lang), n.group(0))
            else:
                n_spans = len(rd.spans)
                if any(ch in _DIGIT_SET for ch in tok):
                    lab, tts = rd.mixed_piece(tok, start)
                else:
                    lab, tts = rd.word_piece(tok, start)
                    if not any(sp.kind == "override" for sp in rd.spans[n_spans:]):
                        ref = _tc.translit(tok, lang)
                        if lab != ref:  # not expected (the walk does translit's lookups): the label stays translit's
                            _warn_label_mismatch(tok, lang)
                            lab = ref
                label_parts.append(lab)
                tts_parts.append(_pad(tts, S, start, start + len(tok)))
            pos = m.end()
        label_parts.append(seg[pos:])
        tts_parts.append(seg[pos:])

    pos = 0
    for s, e, k in cut:
        plain(S[pos:s], pos)
        if k == "tag":
            # an HTML tag is not spoken: removed from tts; the label keeps translit's reading of it, which the ASR
            # label normaliser cannot read (``<br>`` -> ``<बीआर>``), so the row is flagged. A tag glued to a word cuts
            # the whitespace token there (``fileఫైల్<br>``: ``fileఫైల్`` is read as its own token).
            rd.label_unsupported = True
            label_parts.append(_tc.translit(S[s:e], lang))
            tts_parts.append(" ")
        else:
            lab, tts = rd.url_piece(S[s:e], s)
            label_parts.append(lab)
            tts_parts.append(_pad(tts, S, s, e))
        pos = e
    plain(S[pos:], pos)
    pre_label, pre_tts = "".join(label_parts), "".join(tts_parts)

    left_latin: list = []
    if reading == "latin-v1":  # same label / spans, the TTS side read by textnorm.latin_v1
        from . import latin_v1 as _lv1

        def lv1(text: str) -> str:
            # the scheme goes first: the keep pass would split "https://" into "https:, , " (read_latin drops it)
            text = _lv1.strip_url_scheme(_lv1.strip_ordinal_suffixes(text))
            return _lv1.read_latin(normalize_for_inference(text, lang, latin="keep").text, lang)

        def user_override(sp) -> bool:  # kind "override" also marks translit's own lexicon overrides (A6)
            return sp.kind == "override" and _lookup(rd.ov, sp.src) is not None

        pos, parts = 0, []
        for sp in sorted((sp for sp in rd.spans if user_override(sp)), key=lambda sp: sp.start):
            parts += [S[pos:sp.start], sp.tts]  # a caller's override wins in tts too (applied before read_latin)
            pos = sp.end
        pre_tts = "".join(parts) + S[pos:]
        inner = normalize_for_inference(_lv1.strip_url_scheme(_lv1.strip_ordinal_suffixes(pre_tts)), lang,
                                        latin="keep")
        text_out = _lv1.read_latin(inner.text, lang)
        left_latin = [m.group(0) for m in re.finditer(rf"[{_inf._LATIN_INF}]+", text_out)]
        left_latin += _lv1.unread_letters(inner.text)  # ß ø æ ł: no reading, dropped by read_latin
        rd.spans = [sp if sp.kind == "number" else
                    replace(sp, tts_reader="latin-v1", tts=sp.tts if user_override(sp) else lv1(sp.src))
                    for sp in rd.spans]
    else:
        inner = normalize_for_inference(pre_tts, lang, latin="drop")
        text_out = inner.text
    if vocab is None:
        global _warned_no_vocab
        if strict and not _warned_no_vocab:
            _warned_no_vocab = True
            warnings.warn("textnorm.latin.spoken_form(strict=True) without vocab= / model_folder=: the vocabulary "
                          "check (A7) is skipped", stacklevel=3)
        fitted, removed = text_out, ()
    else:
        fitted, removed = fit_vocab(text_out, vocab)

    special_at = bytearray(len(S))
    for a, b, _ in cut:
        special_at[a:b] = b"\x01" * (b - a)

    def in_special(i: int) -> bool:
        return bool(special_at[i])

    dropped = [d for d in inner.dropped_spans if d] + left_latin
    symbols = _symbols(S, lang, in_special)
    oov = [c for c in removed if unicodedata.category(c)[0] in "LM"]
    meaning = _meaning_dropped(S, lang, vocab, in_special)
    if strict:
        if dropped or symbols:
            raise SpokenFormError("dropped_span", f"would be dropped: {dropped + symbols}", dropped + symbols)
        if oov:
            raise SpokenFormError("oov_char", f"not in the model vocabulary: {oov}", oov)
        if meaning:
            raise SpokenFormError("meaning_dropped", f"sign / range / fraction lost in: {meaning}", meaning)
    flags = set()
    for cond, flag in ((dropped, "latin_dropped"), (symbols, "symbol_dropped"), (oov, "oov_char"),
                       (meaning, "meaning_dropped")):
        if cond:
            flags.add(flag)
    punct_removed = {c for c in removed if unicodedata.category(c)[0] not in "LM"}
    for c in set(pre_tts) - set(text_out):  # mapped / removed by the cleaner's punctuation policy
        if unicodedata.category(c)[0] in "PS" and c not in _READ_SYMBOLS and c not in symbols \
                and not _only_in_numbers(pre_tts, c):
            punct_removed.add(c)
    if punct_removed:
        flags.add("punct_fitted")
    for kind, flag in (("lexicon", "lexicon_used"), ("letters", "letters_used"), ("override", "override_used"),
                       ("expand", "expand_used"), ("rules", "latin_rules_fallback"), ("url", "url_read")):
        if kind in rd.kinds:
            flags.add(flag)
    if reading == "latin-v1":
        flags.add("latin_v1_read")
    if rd.kinds & {"number", "mixed"}:
        flags.add("number_read")
    label_rest = any(ch in _READ_SYMBOLS for ch in pre_label)  # (URL readings hold none)
    if rd.label_unsupported or label_rest or label_unsupported_status(pre_label, lang).startswith("ambiguous"):
        flags.add("label_unsupported")  # also: a symbol tts reads but asrnorm's character filter deletes (500₹, &)
    sf = SpokenForm(
        tts_text=fitted,
        label_text=pre_label,
        spans=tuple(sorted(rd.spans, key=lambda sp: (sp.start, sp.end))),
        flags=frozenset(flags),
        dropped_spans=tuple(dropped + symbols),
        removed_chars=tuple(sorted(punct_removed)),
        versions=_versions(lang, reading),
    )
    return sf, inner


def spoken_form(text: str, lang: str, *, overrides=None, vocab=None, model_folder=None, reading: str = "translit",
                strict: bool = True) -> SpokenForm:
    """Read the Latin (and the numbers) of ``text`` for a ``lang`` model: ``SpokenForm(tts_text, label_text,
    spans, flags, dropped_spans, removed_chars, versions)``. See the module docstring.

    ``overrides``: ``{latin: native text | "@letters"}`` (exact key, then lower-case; a whole token or one Latin
    run; wins over the lexicon in both strings). ``vocab``: the model's characters (``vocab_of(...)``, a config
    path / dict, or any set of characters); ``model_folder``: shorthand for ``vocab=vocab_of(model_folder)``.
    ``reading``: ``"translit"`` (default) or ``"latin-v1"`` (TTS side only; labels unchanged).
    ``strict``: raise ``SpokenFormError`` instead of flagging a silent loss."""
    return _read(text, lang, overrides, _resolve_vocab(vocab, model_folder), reading, strict)[0]


def _read_for_inference(text: str, lang: str, reading: str):
    """``normalize_for_inference(text, lang, latin="read", reading=...)`` : ``spoken_form``
    with ``strict=False`` and no vocabulary, as a ``NormalizationResult``."""
    from .core import FLAGS, NormalizationResult

    sf, inner = _read(text, lang, None, None, reading, strict=False)
    flags = set(inner.flags) | (sf.flags & {"latin_dropped", "symbol_dropped"})
    return NormalizationResult(
        text=sf.tts_text,
        lang=lang,
        normalization_applied=["latin_read"] + list(inner.normalization_applied),
        latin_spans=[],
        flags=[f for f in FLAGS + _inf.INFERENCE_FLAGS if f in flags],
        dropped_spans=list(sf.dropped_spans),
    )
