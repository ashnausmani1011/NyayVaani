"""Inference-mode text cleaner of ``textnorm`` (since NORMALIZATION_VERSION "5"): :func:`normalize_for_inference`.

For text typed into a released model (an app, a demo, a benchmark prompt), never for building the dataset. The
dataset contract is ``normalize_for_chars`` (v5 left it byte-identical to v4; v6 added three script fixes to it,
so they now run in both modes, see stage B). This function returns the
same canonical ``text_char`` form, so a vocabulary built from dataset rows covers its output, but it also reads
what the dataset path leaves raw: every number (no digit is ever left), Latin acronyms (native letter names),
other Latin words (dropped by default), symbols and emoji.

Pipeline
---------------------------------------
(A) Pre-pass on the raw text, for what ``normalize_for_chars`` would otherwise destroy or misread:
    NFC + whitespace collapse; fullwidth U+FF01-FF5E -> ASCII (digits and letters too); NFKC fold of the Latin
    ligatures U+FB00-FB06, the mathematical alphanumerics U+1D400-1D7FF and the letters of the Letterlike
    Symbols block U+2100-214F (``ℹ`` -> ``i``) only; HTML tags (known tag names, ``<b>``, ``<br/>``,
    ``<a href=...>``) removed; Indic + ``latin="drop"``: URLs and e-mails / UPI handles cut as one span each
    (``dropped_spans``), before a digit inside them can be split off or read (a handle = the last domain label
    has a letter and the local part is empty, has a Latin letter or holds >= 7 ASCII/native digits; ``20@kg``
    and ``@Rs.40`` are "at the rate of"); ``°`` -> degree word; variation selectors,
    keycap, tag characters, emoji and other So/Sk symbols removed; P4 mr र्‍ -> ऱ् (the bn/as ত্‍ -> ৎ rule is
    dataset mode since v6); OM where the vocabulary has no sign; ॥ per language; bn ৻ at a sentence end;
    ta number signs ௰ ௱ ௲; formal clock times (ALL ``H:MM`` and ``24:00``, ``H.MM`` before an o'clock
    word, en ``am``/``pm``; before the v4 corpus conventions); ``dd-mm-yyyy`` dates; Latin scale words after a
    number (also ``cr``/``cr.``/``crs``); currency (₹ Rs. Rs INR $ ৳ ૱ ௹) -> the digits stay and the currency
    word goes after them (after a following scale word, then always plural; gu: before, for a sign typed before
    the amount); ``x`` between numbers -> ``×``; mixed alphanumerics split (``4G`` -> ``4 G``, ``COVID-19`` ->
    ``COVID 19``); en: all-caps ``X&Y`` -> spelled letters + "and" (``AT&T`` -> ``A T and T``).
(B) ``normalize_for_chars`` unchanged (dataset rules, including the v4 conventions for dates/percent and, since
    v6, bn/as ত্‍ -> ৎ, ml AU sign ൌ -> ൗ and ml dot reph ൎ+C -> ർ+C / ൎയ്യ -> ര്യ). If it
    verbalized digits, it runs once more: its context rules (hi/pa I-danda, a Latin gloss after a word) saw the
    raw digit as the neighbour and may fire now that the number is a word.
(C) Post-pass on its output: numbers still raw (generic decimal, percent, ``dd/mm/yyyy`` and ``dd.mm.yyyy``
    dates, then the digit-by-digit fallback, flag ``numeric_fallback``); Indic + ``latin="drop"``: all-caps
    ``X&Y``, dotted acronyms (``U.S.A.``), ``[A-Z]{2,6}`` acronyms and single capitals -> letter names, then
    every other Latin span is dropped (``Latin & Latin`` is one span; the Latin class here also covers Latin
    Extended Additional / C / D / E and the IPA blocks, ``Việt``, ``ẞ``; ``core._LATIN`` is unchanged; flag
    ``latin_dropped``, text in ``dropped_spans``); ``& / @ + × % =`` read or removed; markup ``< > _ * #``
    stripped; ``…`` -> ``.``; punctuation the language's training vocabulary lacks is mapped to one it has or
    dropped (flag ``symbol_dropped``); empty brackets and orphan punctuation left by a drop are removed; last,
    te nakaara pollu U+0C5D -> న്. (The v5 ml script fixes moved to dataset mode in v6; stage D applies them to
    whatever the post-pass changed, e.g. a dot reph before a letter name.)
Call it per sentence: the cost grows with length and with the number of digit groups (corpus p95 <= 0.5 ms;
a 330-character digit-heavy text takes about 1.7 ms).

(D) ``normalize_for_chars`` again: canonicalizes table spellings (as র -> ৰ, nukta, chillu). The result is
    a fixpoint of ``normalize_for_chars`` and ``normalize_for_inference`` is idempotent in both ``latin`` modes
    (tests, the all-row check and the fuzz runs).

``latin="keep"`` (IPA / eSpeak consumers, whose Latin reading is ``phonemes``' en-us voice): Latin text and
acronyms stay; everything else is as above. ``en`` never drops or spells Latin.
``latin="read"`` (INFERENCE_VERSION "6.1"): Indic Latin is read in native script by
``textnorm.latin.spoken_form(text, lang, reading=..., strict=False)`` (translit-1.2 readings, imported lazily),
then the ``drop`` pipeline runs on the result (step ``latin_read``); en: same as ``keep``. ``drop`` / ``keep``
output is byte-identical to "6".
``result.text`` is ``text_char`` form; eSpeak consumers call ``espeak_layer(result.text, lang)``.

Flags: ``normalize_for_chars`` flags except ``numeric_unsupported`` (always resolved here), plus
``INFERENCE_FLAGS``. All tables are in ``_inference_tables.py`` (generated, code points only).
Known limits: see the package docstring.
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from collections.abc import Iterable, Mapping

from . import _inference_tables as T
from . import numbers as N
from .core import FLAGS, NormalizationResult, _check_lang, _LATIN, nfc_whitespace, normalize_for_chars

__all__ = ["INFERENCE_FLAGS", "INFERENCE_STEPS", "INFERENCE_VERSION", "LATIN_MODES", "PAUSE_LIKE", "fit_vocab",
           "normalize_for_inference", "vocab_of"]

#: Version of the inference cleaner. "6.1" = v6 plus ``latin="read"``; ``drop`` / ``keep`` output is
#: unchanged from "6" (byte-identity test). The dataset contract stays ``NORMALIZATION_VERSION`` "6".
INFERENCE_VERSION = "6.1"
#: Flags only ``normalize_for_inference`` sets (kept apart from the dataset ``FLAGS``).
INFERENCE_FLAGS = ("numeric_fallback", "latin_dropped", "symbol_dropped")
#: ``"read"``: Latin read by ``textnorm.latin.spoken_form`` (Indic); en: = ``"keep"``.
LATIN_MODES = ("drop", "keep", "read")
#: Inference step names (in ``normalization_applied``, around the ``normalize_for_chars`` steps).
PRE_STEPS = (
    "inf_fullwidth", "inf_compat_fold", "inf_tags_stripped", "inf_url_email_dropped", "inf_degree",
    "inf_symbols_stripped", "inf_zwj_sequences", "inf_om_ganda", "inf_double_danda", "inf_ta_number_signs",
    "inf_time", "inf_date", "inf_by_sign", "inf_en_caps_ampersand", "inf_alnum_split", "inf_latin_scale",
    "inf_currency",
)
POST_STEPS = (
    "inf_numbers", "inf_numeric_fallback", "inf_caps_ampersand", "inf_acronyms", "inf_latin_dropped",
    "inf_symbols_read", "inf_markup_stripped", "inf_punct_mapped", "inf_orphans_removed", "inf_script_fixes",
)
#: the step of ``latin="read"``: ``textnorm.latin`` replaced the Latin before the ``drop`` pipeline ran
READ_STEPS = ("latin_read",)
INFERENCE_STEPS = PRE_STEPS + POST_STEPS + READ_STEPS


def _c(*cps: int) -> str:
    return "".join(map(chr, cps))


_D = re.escape(N.DIGIT_CHARS)
_DIGIT_SET = frozenset(N.DIGIT_CHARS)
#: word characters: \w plus every Indic letter and mark (vowel signs are not \w)
_W = r"\w" + _c(0x0900) + "-" + _c(0x0DFF)

# ------------------------------------------------------------------ (A) pre-pass tables

_FULLWIDTH = {c: c - 0xFEE0 for c in range(0xFF01, 0xFF5F)}
_FULLWIDTH[0x3000] = 0x20  # ideographic space
#: NFKC-folded in the pre-pass (NFC keeps them): Latin ligatures U+FB00-FB06 (``ﬁ`` -> ``fi``),
#: mathematical alphanumerics U+1D400-1D7FF (bold/italic letters and digits) and the letters (category
#: L) of the Letterlike Symbols block U+2100-214F whose NFKC form is Latin (``ℹ`` -> ``i``, ``ℓ`` -> ``l``), so
#: that they drop as Latin; the Hebrew/Greek ones (``ℵ`` -> Hebrew alef, ``Ω``) are left as typed.
#: Nothing else is NFKC-folded.
_LETTERLIKE = "".join(
    chr(cp) for cp in range(0x2100, 0x2150)
    if unicodedata.category(chr(cp))[0] == "L" and unicodedata.normalize("NFKC", chr(cp)) != chr(cp)
    and all("LATIN" in unicodedata.name(ch, "") for ch in unicodedata.normalize("NFKC", chr(cp))))
_COMPAT_FOLD_RE = re.compile("[" + _c(0xFB00) + "-" + _c(0xFB06) + _c(0x1D400) + "-" + _c(0x1D7FF)
                             + re.escape(_LETTERLIKE) + "]")
#: an HTML/XML tag (``<b>``, ``</b>``, ``<br/>``, ``<a href=...>``), removed before ``/`` is read.
#: Known tag names only, and attributes only when they contain ``=`` (``x<y and y>z`` is not a tag).
_HTML_TAGS = ("a abbr b big blockquote body br center cite code dd del div dl dt em font h1 h2 h3 h4 h5 h6 head "
              "hr html i img ins kbd li mark ol p pre q s small span strike strong sub sup table tbody td th "
              "thead tr tt u ul")
_HTML_TAG_RE = re.compile(r"</?(?:" + "|".join(_HTML_TAGS.split()) + r")(?![A-Za-z0-9])"
                          r"(?:\s+[^<>=]*=[^<>]*?)?\s*/?>", re.I)
_DEGREE = _c(0x00B0)
_STRIP_EMPTY = frozenset([*range(0xFE00, 0xFE10), 0x20E3, *range(0xE0020, 0xE0080)])  # VS, keycap, tags
_EMOJI_RANGES = ((0x1F000, 0x1FAFF), (0x2600, 0x27BF))
_ZWJ = _c(0x200D)
_EYELASH_RA_OLD = _c(0x0930, 0x094D, 0x200D)       # र्‍
_EYELASH_RA = _c(0x0931, 0x094D)                   # ऱ्
_TE_NAKAARA_POLLU, _TE_NA_VIRAMA = _c(0x0C5D), _c(0x0C28, 0x0C4D)
_OM_SIGNS = _c(0x0950, 0x0AD0)                     # ॐ, gu ૐ
_DANDA, _DOUBLE_DANDA = _c(0x0964), _c(0x0965)
#: ॥: hi bn or mr as -> ।; gu -> "." (no danda in gu); pa keeps it; as: after a number
#: it means "and a half" (৭॥ = 7½, 6 of 8 corpus rows). Other languages: the punctuation policy below.
_DOUBLE_DANDA_MAP = {"hi": _DANDA, "bn": _DANDA, "or": _DANDA, "mr": _DANDA, "as": _DANDA, "gu": "."}
_AS_HALF_RE = re.compile(rf"([{_D}]+)\s?{_DOUBLE_DANDA}")
_BN_GANDA_END_RE = re.compile(_c(0x09FB) + r"(?=\s|$)")
_TA_SIGNS = {chr(0x0BF0): 10, chr(0x0BF1): 100, chr(0x0BF2): 1000}
_TA_SIGN_RUN_RE = re.compile("[" + _c(0x0BE6) + "-" + _c(0x0BF2) + "]*[" + _c(0x0BF0) + "-" + _c(0x0BF2) + "]["
                             + _c(0x0BE6) + "-" + _c(0x0BF2) + "]*")
#: H:MM, or H.MM when an o'clock word (or en am/pm) follows (``10.30`` alone stays a decimal)
_TIME_RE = re.compile(rf"(?<![{_D}:.,/])([{_D}]{{1,2}})([:.])([{_D}]{{2}})(?![{_D}]|[:.,/][{_D}])")
#: en: ``am`` / ``pm`` / ``a.m.`` after a time (read "a m" / "p m"). The dot after ``am`` is never
#: taken (it is a full stop); the final dot of ``a.m.`` is handled in ``_times``
_EN_AMPM_RE = re.compile(r"\s*([AaPp])(\.)?\s?[Mm](?![A-Za-z])")
_SPACES_RE = re.compile(r"\s+")
_HYPHEN_DATE_RE = re.compile(rf"(?<![{_D}\-])([{_D}]{{1,2}})-([{_D}]{{1,2}})-([{_D}]{{4}})(?![{_D}]|-[{_D}])")
_NEXT_WORD_RE = re.compile(r"\s+(\S+)")
#: a Latin scale word after a number; ``cr`` / ``cr.`` / ``crs`` = crore (the abbreviation dot is
#: consumed unless it ends the text)
_LATIN_SCALE_RE = re.compile(rf"(?<=[{_D}])\s*\b(?:(thousands?|lakhs?|lacs?|crores?|millions?|billions?)\b"
                             rf"|(crs?)\b(?:\.(?!\s*$))?)", re.I)
_RUPEE_SIGN, _TAKA_SIGN = _c(0x20B9), _c(0x09F3)
_GU_RUPEE_SIGN, _TA_RUPEE_SIGN = _c(0x0AF1), _c(0x0BF9)
_NUM = rf"[{_D}](?:[{_D}]|[,.](?=[{_D}]))*"
_CUR_PREFIX_RE = re.compile(
    rf"(?P<cur>{_RUPEE_SIGN}|{_TAKA_SIGN}|{_GU_RUPEE_SIGN}|{_TA_RUPEE_SIGN}|\$|(?<![A-Za-z])(?:Rs\.?|INR)(?![A-Za-z]))"
    rf"\s?(?P<num>{_NUM})(?P<dash>\s*/-)?")
_CUR_SUFFIX_RE = re.compile(
    rf"(?<![{_D}.,])(?P<num>{_NUM})\s?(?P<cur>{_RUPEE_SIGN}|{_TAKA_SIGN}|{_GU_RUPEE_SIGN}|{_TA_RUPEE_SIGN})"
    rf"(?P<dash>\s*/-)?")
_BY_SIGN_RE = re.compile(rf"(?<=[{_D}])\s*[xX]\s*(?=[{_D}])")
_ALNUM_RE = re.compile(r"[A-Za-z]+")
_CAPS_AMP_RE = re.compile(r"(?<![A-Za-z])([A-Z]{1,6})\s*&\s*([A-Z]{1,6})(?![A-Za-z])")

# ------------------------------------------------------------------ (C) post-pass tables

_DOTTED_RE = re.compile(r"(?<![A-Za-z.])((?:[A-Z]\.)+[A-Z])(?![A-Za-z])")
_ACRONYM_RE = re.compile(r"(?<![A-Za-z])[A-Z]{2,6}(?![A-Za-z])")
#: a single capital (Vitamin D, Plan B, 4G); not an English "A"/"I" before a lowercase word ("A cat")
_SINGLE_CAP_RE = re.compile(r"(?<![A-Za-z'" + _c(0x2019) + r".])(?:[B-HJ-Z]|[AI](?!\s+[a-z]))(?![A-Za-z'"
                            + _c(0x2019) + "])")
#: inference-only Latin letter class: ``core._LATIN`` (U+0041-024F letters, unchanged: dataset mode)
#: plus the other Latin letter blocks (IPA and phonetic extensions, Latin Extended Additional / C / D / E / F / G,
#: superscript/subscript Latin letters), so that drop mode leaves no Latin letter (``Việt``, ``ẞ``)
_LATIN_INF = _LATIN + "".join(_c(a) + "-" + _c(b) for a, b in (
    (0x0250, 0x02AF), (0x1D00, 0x1DBF), (0x1E00, 0x1EFF), (0x2090, 0x209C), (0x2C60, 0x2C7F), (0xA720, 0xA7FF),
    (0xAB30, 0xAB6F), (0x10780, 0x107BF), (0x1DF00, 0x1DFFF))) + _c(0x2071, 0x207F)
_COMBINING = _c(0x0300) + "-" + _c(0x036F)  # combining diacritics that NFC cannot compose stay with their letter
_LATIN_WORD_INF = (rf"[{_LATIN_INF}][{_LATIN_INF}{_COMBINING}]*(?:['{_c(0x2019)}.-][{_LATIN_INF}]"
                   rf"[{_LATIN_INF}{_COMBINING}]*)*")
_LATIN_SPAN_INF_RE = re.compile(rf"{_LATIN_WORD_INF}(?:\s+{_LATIN_WORD_INF})*")
#: a URL: ASCII only, trailing sentence punctuation is not part of it
_URL_RE = re.compile(r"(?<![A-Za-z0-9])(?:https?://|www\.)[!-~]+", re.I)
_URL_TRAIL = frozenset(".,;:!?'\")]}")
#: an e-mail / UPI handle candidate: a local part of ASCII letters/digits/``._%+-`` or native digits (a comma
#: between digits belongs to it, as corpus ``98,277,997973@hdfcbank``), or none (``নয়@okicici``: the Indic word
#: stays), then ``@`` and an ASCII domain. ``_is_handle`` decides.
_EMAIL_RE = re.compile(rf"(?:[A-Za-z0-9._%+-]|[{_D}]|(?<=[{_D}]),(?=[{_D}]))*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*")
_HANDLE_MIN_DIGITS = 7  # a digits-only local part is a phone-number UPI handle from this length on
_LATIN_DROP_RE = re.compile(rf"{_LATIN_WORD_INF}(?:(?:\s+|\s*[&/+]\s*){_LATIN_WORD_INF})*")
_HAS_LATIN_RE = re.compile(rf"[{_LATIN_INF}]")
_KEEP_AMP_RE = re.compile(rf"(?<=[{_LATIN_INF}])\s*&\s*(?=[{_LATIN_INF}])")
_SLASH_DASH_RE = re.compile(r"\s*/-")
_SLASH_WORDS_RE = re.compile(rf"(?<=[{_W}])\s*/\s*(?=[{_W}])")
_MARKUP_RE = re.compile(r"[<>_*#~^{}\\`]")
_EMPTY_BRACKETS_RE = re.compile(r"\(\s*\)|\[\s*\]|\{\s*\}|\"\s*\"")
_PUNCT_RUN_RE = re.compile(r"([,;:])(?:\s*[,;:])+")
_LEADING_PUNCT_RE = re.compile(r"^[\s,;:.|\-" + _DANDA + "]+")
_SPACE_BEFORE_PUNCT_RE = re.compile(r"\s+(?=[,;:.!?" + _DANDA + "])")
_APOSTROPHES = frozenset("'" + _c(0x2019, 0x2018, 0x02BC))
#: always mapped, whatever the vocabulary (P3 acceptance): … -> ".", « » -> '"', • removed
_ALWAYS_MAP = {_c(0x2026): ".", _c(0x00AB): '"', _c(0x00BB): '"', _c(0x2022): " "}
#: a symbol not in the language's PUNCT_OK goes to the first of these that is, else it is dropped
_PUNCT_FALLBACK = {
    **{ch: ('"', "'") for ch in _c(0x201C, 0x201D, 0x201E, 0x201F, 0x2033, 0x0022)},
    **{ch: ("'", _c(0x2019)) for ch in _c(0x2018, 0x2019, 0x201A, 0x201B, 0x2032, 0x0027)},
    **{ch: ("-", ",") for ch in _c(0x2013, 0x2014, 0x2015, 0x2212, 0x2010, 0x2011)},
    _DANDA: (".",),
    _DOUBLE_DANDA: (_DANDA, "."),
    _c(0x09F7): (_DANDA, "."),   # ৷ (Bengali four-numerator typed as a danda)
    "|": (_DANDA, "."),
    ";": (",",), ":": (",",), "!": (".",), "?": (".",), _c(0x00B7): (".",),
}


# ------------------------------------------------------------------ helpers


def _int(digits: str) -> int:
    return int(N._ascii(digits))


def _card(n: int, lang: str) -> str:
    return N.cardinal(n, lang)


def _letters(caps: str, lang: str) -> str:
    return " ".join(T.LETTERS[lang][ord(ch) - 0x41] for ch in caps)


def _w(key: str, lang: str):
    """A word from the tables (English from T.EN)."""
    if lang == "en":
        return T.EN.get(key)
    return {
        "decimal": T.DECIMAL, "percent": T.PERCENT, "rupee": T.RUPEE, "rupee_one": T.RUPEE_ONE,
        "dollar": T.DOLLAR, "taka": T.TAKA, "or": T.OR_WORD, "plus": T.PLUS_WORD, "by": T.BY_WORD,
        "at": T.AT_WORD, "and": T.EN_AND, "degree": T.DEGREE, "million": T.MILLION, "billion": T.BILLION,
        "om": T.OM,
    }[key].get(lang)


def _scale_word(key: str, lang: str):
    if lang == "en":
        return T.EN[key]
    if key in ("million", "billion"):
        return _w(key, lang)
    if key == "thousand" and lang in N._FUSED_THOUSANDS:
        return N._FUSED_THOUSANDS[lang]["special"][1][0]
    return N._SCALES[lang][key][0]


def _scale_key(word: str) -> str:
    w = word.lower().rstrip("s")
    return {"lac": "lakh", "cr": "crore"}.get(w, w)


def _pad(words: str, text: str, start: int, end: int, lang: str) -> str:
    """Spacing of inserted words, as in numbers.verbalize_digits: joined to an Indic letter (case suffix),
    separated from a Latin letter (and in en)."""
    before = text[start - 1] if start > 0 else ""
    after = text[end] if end < len(text) else ""
    if before.isalpha() and (lang == "en" or N._is_latin_letter(before)):
        words = " " + words
    if after.isalpha() and (lang == "en" or N._is_latin_letter(after)):
        words = words + " "
    return words


def _hour_word(h: int, lang: str) -> str:
    """The hour before an o'clock word: attributive ta/ml ஒரு/ഒരു for 1, te ఒంటి (from ``hour_one``)."""
    t = T.TIME[lang]
    if h == 1 and "hour_one" in t:
        return t["hour_one"].split()[0]
    one = N._ONE_ATTRIBUTIVE.get(lang)
    return one if (h == 1 and one) else _card(h, lang)


def _time_words(h: int, m: int, lang: str) -> str:
    """Formal clock reading. en: ten thirty / seven oh five / ten o'clock."""
    if lang == "en":
        if m == 0:
            return f"{_card(h, lang)} o'clock"
        return f"{_card(h, lang)} {'oh ' if m < 10 else ''}{_card(m, lang)}"
    t = T.TIME[lang]
    one = N._ONE_ATTRIBUTIVE.get(lang)
    if h == 1 and "hour_one" in t:
        if m == 0:
            return t["hour_one"]
        head = t["hour_one"] + " "
    else:
        hw = _hour_word(h, lang)
        if m == 0:
            return hw + t["oclock"]
        head = hw + t["conn"]
    mw = one if (m == 1 and one) else _card(m, lang)
    return head + mw + (t.get("minute_one", t["minute"]) if m == 1 else t["minute"])


def _year(digits: str, lang: str) -> str:
    # v4 year readings in both modes (the research's or/pa/gu/te/kn year styles are a backlog item)
    return N._integer(N._ascii(digits), lang, year_style=len(digits) == 4)


def _date_words(d: int, mo: int, year_digits: str, lang: str):
    if not (1 <= d <= 31 and 1 <= mo <= 12):
        return None
    year = _year(year_digits, lang)
    if lang == "en":
        return f"{N._en_ordinal(d)} {T.EN['months'][mo - 1]} {year}"
    order = T.DATE_ORDER[lang]
    if order == "TA":
        stem = N._drop_final_u(_card(d, lang))
        if stem is not None:
            return f"{N._TA_MONTHS[mo - 1]} {stem}{N._TA_ORDINAL} {N._TA_DATE_WORD} {year}"
        order = "DMY"
    if order == "DMY_NUM":
        return f"{_card(d, lang)} {_card(mo, lang)} {year}"
    if order == "YMD":
        return f"{year} {T.MONTHS[lang][mo - 1]} {_card(d, lang)}"
    return f"{_card(d, lang)} {T.MONTHS[lang][mo - 1]} {year}"


def _number_words(body: str, lang: str):
    """Integer / grouped / decimal body -> words, else None."""
    if any(ch in body for ch in ":/") or body.count(".") > 1:
        return None
    if "." in body:
        int_part, frac = body.split(".")
        int_digits = N._grouped(int_part) if "," in int_part else int_part
        if int_digits is None or "," in frac:
            return None
        return f"{N._integer(int_digits, lang, year_style=False)} {_w('decimal', lang)} {N.read_digits(frac, lang)}"
    if "," in body:
        digits = N._grouped(body)
        return N._integer(digits, lang, year_style=False) if digits else None
    return N._integer(body, lang, year_style=True)


def _fallback_words(token: str, lang: str) -> str:
    """Digit-by-digit reading of every digit run; separators become spaces."""
    parts = re.findall(rf"[{_D}]+", token)
    return " ".join(N.read_digits(p, lang) for p in parts)


# ------------------------------------------------------------------ (A) pre-pass


#: candidates for the symbol strip: not a word char, not space, not in the Indic blocks (vowel signs are not \w)
_SYMBOL_CANDIDATE_RE = re.compile(r"[^\w\s" + _c(0x0900) + "-" + _c(0x0DFF) + "]")


def _strip_symbols(text: str, lang: str) -> str:
    keep = T.PUNCT_OK.get(lang, "")

    def repl(m: re.Match) -> str:
        ch = m.group(0)
        cp = ord(ch)
        if cp in _STRIP_EMPTY:
            return ""
        if any(a <= cp <= b for a, b in _EMOJI_RANGES):
            return " "
        if unicodedata.category(ch) in ("So", "Sk") and ch not in keep:
            return " "
        return ch

    return _SYMBOL_CANDIDATE_RE.sub(repl, text)


def _ta_sign_value(run: str) -> int:
    total, cur, i = 0, None, 0
    while i < len(run):
        ch = run[i]
        if ch in _TA_SIGNS:
            term, last = (cur if cur is not None else 1) * _TA_SIGNS[ch], _TA_SIGNS[ch]
            cur = None
            i += 1
            while i < len(run) and run[i] in _TA_SIGNS and _TA_SIGNS[run[i]] > last:
                last = _TA_SIGNS[run[i]]
                term *= last
                i += 1
            total += term
        else:
            j = i
            while j < len(run) and run[j] not in _TA_SIGNS:
                j += 1
            cur = _int(run[i:j])
            i = j
    return total + (cur or 0)


def _next_word(text: str, end: int):
    """(start, end) of the letters/marks run after whitespace at ``end`` (trailing punctuation excluded)."""
    sp = _SPACES_RE.match(text, end)
    if not sp:
        return None
    j = sp.end()
    while j < len(text) and unicodedata.category(text[j])[0] in "LM":
        j += 1
    return (sp.end(), j) if j > sp.end() else None


def _times(text: str, lang: str) -> str:
    """Formal times. A typed o'clock word after the time (``10:30 बजे``, ``10:00 மணிக்கு``):
    - H:00: only the hour is read (attributive one), the typed word supplies "o'clock";
    - H:MM and exactly the o'clock word: it is absorbed (``दस बजकर तीस मिनट``);
    - H:MM and an inflected o'clock word (ta மணிக்கு, te గంటలకు, kn ಗಂಟೆಗೆ): the word is kept with its case and
      the time is read "<H> <MM>" (no doubled o'clock word); as (v4 corpus convention ``বজাত``): বজা is
      replaced by the formal reading and its case suffix stays on মিনিট.
    ``H.MM`` is a time only before such a word (or en am/pm). 24:00 is read like any H:00; en ``am``/``pm``
    after a time -> "a m" / "p m" (no "o'clock")."""
    stem = None if lang == "en" else T.TIME[lang].get("stem")
    oclock = None if lang == "en" else T.TIME[lang]["oclock"].strip()
    out, pos = [], 0
    for m in _TIME_RE.finditer(text):
        h, mi = _int(m.group(1)), _int(m.group(3))
        if not (h <= 23 and mi <= 59 or h == 24 and mi == 0):
            continue
        start, end = m.span()
        nxt = _next_word(text, end) if stem else None
        word = text[nxt[0]:nxt[1]] if nxt else ""
        typed = bool(stem and word.startswith(stem))
        ampm = _EN_AMPM_RE.match(text, end) if lang == "en" else None
        if m.group(2) == "." and not (typed or ampm):
            continue  # a decimal
        if ampm:
            words = (_card(h, lang) if mi == 0 else _time_words(h, mi, lang)) + f" {ampm.group(1).lower()} m"
            end = ampm.end()
            if ampm.group(2) and text.startswith(".", end):  # "a.m.": its final dot is taken; it is also the
                end += 1                                      # full stop at the end or before a capital
                rest = text[end:]
                if not rest.strip() or (rest[0].isspace() and rest.lstrip()[0].isupper()):
                    words += "."
        elif typed and mi == 0:
            words = _hour_word(h, lang)
        elif typed and word == oclock:
            words, end = _time_words(h, mi, lang), nxt[1]
        elif typed and lang == "as":
            words, end = _time_words(h, mi, lang), nxt[0] + len(stem)
        elif typed:
            words = f"{_card(h, lang)} {_card(mi, lang)}"
        else:
            words = _time_words(h, mi, lang)
        out.append(text[pos:start])
        out.append(_pad(words, text, start, end, lang))
        pos = end
    out.append(text[pos:])
    return "".join(out)


def _hyphen_dates(text: str, lang: str) -> str:
    def repl(m: re.Match) -> str:
        words = _date_words(_int(m.group(1)), _int(m.group(2)), m.group(3), lang)
        return m.group(0) if words is None else _pad(words, m.string, m.start(), m.end(), lang)

    return _HYPHEN_DATE_RE.sub(repl, text)


def _latin_scales(text: str, lang: str) -> str:
    def repl(m: re.Match) -> str:
        word = _scale_word(_scale_key(m.group(1) or m.group(2)), lang)
        return " " + word if word else m.group(0)

    return _LATIN_SCALE_RE.sub(repl, text)


def _scale_words(lang: str) -> tuple:
    if lang == "en":
        return ("thousand", "lakh", "lakhs", "crore", "crores", "million", "millions", "billion", "billions")
    words = [_scale_word(k, lang) for k in ("thousand", "lakh", "crore", "million", "billion")]
    words += [w for v in N._SCALES[lang].values() for w in v]
    return tuple(sorted({w for w in words if w}, key=len, reverse=True))


def _currency_word(cur: str, amount: str, lang: str, scaled: bool):
    """``scaled``: a scale word follows the amount (``₹1 lakh``): always the plural."""
    one = not scaled and all(ch in _DIGIT_SET for ch in amount) and _int(amount) == 1
    if cur == "$":
        return (_w("dollar_one", lang) if one and lang == "en" else None) or _w("dollar", lang)
    if cur == _TAKA_SIGN:
        return _w("taka", lang)
    if cur == _GU_RUPEE_SIGN and lang == "gu" or cur == _TA_RUPEE_SIGN and lang == "ta":
        return T.NATIVE_RUPEE_SIGN_WORD[lang]
    return (_w("rupee_one", lang) if one else None) or _w("rupee", lang)


def _currency(text: str, lang: str) -> str:
    scales = _scale_words(lang)
    before = lang in T.RUPEE_BEFORE

    def amount(m: re.Match, prefix: bool):
        num, end = m.group("num"), m.end()
        nxt = _NEXT_WORD_RE.match(m.string, end)
        sc = None
        if nxt and m.group("dash") is None:
            w = nxt.group(1)
            sc = next((s for s in scales if w.startswith(s) and not w[len(s):len(s) + 1].isalpha()
                       and unicodedata.category(w[len(s):len(s) + 1] or " ")[0] != "M"), None)
        word = _currency_word(m.group("cur").strip(), m.group("num"), lang, scaled=sc is not None)
        if not word:
            return None, m.end()
        if sc:
            num, end = f"{num} {sc}", nxt.start(1) + len(sc)
        rupee = m.group("cur").strip() not in ("$", _TAKA_SIGN)
        # gu says the rupee word first only for a sign typed BEFORE the amount (250₹ -> 250 રૂપિયા)
        return (f"{word} {num}" if before and rupee and prefix else f"{num} {word}"), end

    for rx in (_CUR_PREFIX_RE, _CUR_SUFFIX_RE):
        out, pos = [], 0
        for m in rx.finditer(text):
            words, end = amount(m, rx is _CUR_PREFIX_RE)
            if words is None:
                continue
            out.append(text[pos:m.start()])
            out.append(_pad(words, text, m.start(), end, lang))
            pos = end
        out.append(text[pos:])
        text = "".join(out)
    return text


def _alnum_split(text: str) -> str:
    """``4G`` -> ``4 G``, ``MP3`` -> ``MP 3``, ``COVID-19`` -> ``COVID 19``; a single letter next to a digit is
    capitalized so that it is spelled (``4g`` -> ``4 G``)."""
    out, pos = [], 0
    for m in _ALNUM_RE.finditer(text):
        s, e = m.span()
        left = s > 0 and text[s - 1] in _DIGIT_SET
        right = e < len(text) and (text[e] in _DIGIT_SET or (text[e] == "-" and e + 1 < len(text)
                                                               and text[e + 1] in _DIGIT_SET))
        if not (left or right):
            continue
        word = m.group(0).upper() if len(m.group(0)) == 1 else m.group(0)
        out.append(text[pos:s])
        out.append((" " if left else "") + word + (" " if right else ""))
        pos = e + (1 if right and text[e] == "-" else 0)
    out.append(text[pos:])
    return "".join(out)


def _pre_pass(text: str, lang: str, latin: str, flags: set, applied: list, dropped: list) -> str:
    def step(name: str, new: str) -> str:
        if new != current:
            applied.append(name)
        return new

    current = nfc_whitespace(text)  # one space, so that "$  20" keeps its currency
    current = step("inf_fullwidth", current.translate(_FULLWIDTH))
    current = step("inf_compat_fold", _COMPAT_FOLD_RE.sub(lambda m: unicodedata.normalize("NFKC", m.group(0)),
                                                          current))
    if "<" in current:
        current = step("inf_tags_stripped", _HTML_TAG_RE.sub(" ", current))
    if lang != "en" and latin == "drop":  # before any digit inside them is split off or read
        n_dropped = len(dropped)
        current = _cut_urls_emails(current, dropped)
        if len(dropped) > n_dropped:
            applied.append("inf_url_email_dropped")
            flags.add("latin_dropped")
    if _DEGREE in current:
        deg = _w("degree", lang)
        current = step("inf_degree", re.sub(r"\s*" + _DEGREE, (" " + deg + " ") if deg else " ", current))
    current = step("inf_symbols_stripped", _strip_symbols(current, lang))
    if applied and applied[-1] == "inf_symbols_stripped":
        flags.add("symbol_dropped")
    if lang == "mr":  # bn/as ত্‍ -> ৎ: dataset mode since v6 (core step khanda_ta, stage B; the ZWJ survives to it)
        current = step("inf_zwj_sequences", current.replace(_EYELASH_RA_OLD, _EYELASH_RA))
    new = current
    om = _w("om", lang)
    if om and any(ch in new for ch in _OM_SIGNS):
        new = re.sub("[" + _OM_SIGNS + "]", om, new)
    if lang == "bn":
        new = _BN_GANDA_END_RE.sub(_DANDA, new)
    current = step("inf_om_ganda", new)
    if _DOUBLE_DANDA in current:
        new = current
        if lang == "as":
            half = N._HALF_PAST_1_2["as"]
            new = _AS_HALF_RE.sub(lambda m: half.get(_int(m.group(1))) or f"{N._AS_HALF_PAST} {_card(_int(m.group(1)), lang)}"
                                  if len(m.group(1)) <= N.MAX_CARDINAL_DIGITS else m.group(0), new)
        if lang in _DOUBLE_DANDA_MAP:
            new = new.replace(_DOUBLE_DANDA, _DOUBLE_DANDA_MAP[lang])
        current = step("inf_double_danda", new)
    if lang == "ta":
        current = step("inf_ta_number_signs", _TA_SIGN_RUN_RE.sub(lambda m: str(_ta_sign_value(m.group(0))), current))
    if ":" in current or "." in current:
        current = step("inf_time", _times(current, lang))
    if "-" in current:
        current = step("inf_date", _hyphen_dates(current, lang))
    current = step("inf_by_sign", _BY_SIGN_RE.sub(" " + _c(0x00D7) + " ", current))  # before the split: 8x10
    if lang == "en":
        current = step("inf_en_caps_ampersand", _CAPS_AMP_RE.sub(
            lambda m: " ".join(m.group(1)) + " and " + " ".join(m.group(2)), current))
    else:
        current = step("inf_alnum_split", _alnum_split(current))  # before scales/currency: 5lakh, Rs250
        current = step("inf_latin_scale", _latin_scales(current, lang))
    current = step("inf_currency", _currency(current, lang))
    return current


# ------------------------------------------------------------------ (C) post-pass


def _numbers(text: str, lang: str, flags: set, applied: list) -> str:
    out, pos = [], 0
    generic = fallback = False
    for m in N._NUM_TOKEN_RE.finditer(text):
        start, end = m.span()
        body, cur, pct = m.group("body"), m.group("cur"), m.group("pct")
        words = None
        seps = N._ascii_seps(body)
        dm = N._DATE_RE.fullmatch(seps) if body.count("/") == 2 or body.count(".") == 2 else None
        if dm and not pct:
            words = _date_words(int(dm.group(1)), int(dm.group(3)), dm.group(4), lang)
        if words is None:
            words = _number_words(body, lang)
            if words is not None and pct:
                pw = _w("percent", lang)
                words = f"{pw} {words}" if lang in T.PERCENT_BEFORE else f"{words} {pw}"
        if words is None:
            words = _fallback_words(body, lang) + (" " + _w("percent", lang) if pct else "")
            fallback = True
        else:
            generic = True
        if cur:  # € £ (no word): the number is read, the sign is left to the punctuation policy
            words = cur.strip() + " " + words
        out.append(text[pos:start])
        out.append(_pad(N._clean(words, lang) if lang != "en" else words, text, start, end, lang))
        pos = end
    out.append(text[pos:])
    if generic:
        applied.append("inf_numbers")
    if fallback:
        applied.append("inf_numeric_fallback")
        flags.add("numeric_fallback")
    return "".join(out)


def _sub_step(rx, repl, text: str, name: str, applied: list) -> str:
    new = rx.sub(repl, text)
    if new != text:
        applied.append(name)
    return new


def _url_spans(text: str) -> list:
    """``(start, end)`` of each URL in ``text`` (trailing sentence punctuation excluded). Shared with
    ``textnorm.latin``, which reads what drop mode cuts."""
    spans = []
    for m in _URL_RE.finditer(text):
        s, e = m.span()
        while e > s + 1 and text[e - 1] in _URL_TRAIL:  # "(see www.x.org)." keeps its ")."
            e -= 1
        spans.append((s, e))
    return spans


def _email_spans(text: str) -> list:
    """``(start, end)`` of each e-mail / UPI handle in ``text`` (``_is_handle``). Shared with ``textnorm.latin``."""
    return [m.span() for m in _EMAIL_RE.finditer(text) if _is_handle(m.group(0))]


def _url_email_spans(text: str) -> list:
    """``(start, end, kind)`` of the URLs (``"url"``) and then the e-mails / handles (``"email"``) of ``text``, as
    ``_cut_urls_emails`` finds them: e-mails are searched with the URLs blanked out. Sorted by start."""
    if "@" not in text and "www" not in text.lower() and "://" not in text:
        return []
    urls = _url_spans(text)
    found = [(s, e, "url") for s, e in urls]
    if "@" in text:
        masked = text
        for s, e in urls:
            masked = masked[:s] + " " * (e - s) + masked[e:]
        found += [(s, e, "email") for s, e in _email_spans(masked)]
    return sorted(found)


def _cut_urls_emails(text: str, dropped: list) -> str:
    """Remove URLs, then e-mails / UPI handles, each as one span (``dropped_spans``)."""
    if "@" not in text and "www" not in text.lower() and "://" not in text:
        return text
    text = _cut(text, _url_spans(text), dropped)
    if "@" in text:
        text = _cut(text, _email_spans(text), dropped)
    return text


def _is_handle(match: str) -> bool:
    """An e-mail / UPI handle (dropped whole), not ``@`` = "at the rate of": the last domain label
    has a letter (``@Rs.40``, ``5kg@40`` are not handles) and the local part is empty, has a Latin letter or
    holds at least 7 digits, ASCII or native (``9876543210@ybl``, ``৯৮৭৬৫৪৩২১০@ybl``; ``20@kg`` is a price)."""
    local, _, domain = match.rpartition("@")
    if not any("A" <= ch <= "Z" or "a" <= ch <= "z" for ch in domain.rsplit(".", 1)[-1]):
        return False
    return (not local or any("A" <= ch <= "Z" or "a" <= ch <= "z" for ch in local)
            or sum(ch in _DIGIT_SET for ch in local) >= _HANDLE_MIN_DIGITS)


def _drop_latin(text: str, dropped: list) -> str:
    text = _cut_urls_emails(text, dropped)  # normally already done by the pre-pass
    spans = []
    for m in _LATIN_DROP_RE.finditer(text):
        s, e = m.span()
        while s > 0 and (text[s - 1] in _APOSTROPHES or text[s - 1] == "-"):
            s -= 1
        while e < len(text) and (text[e] in _APOSTROPHES or text[e] == "-"):
            e += 1
        spans.append((s, e))
    return _cut(text, spans, dropped)


def _cut(text: str, spans: list, dropped: list) -> str:
    if not spans:
        return text
    out, pos = [], 0
    for s, e in sorted(spans):
        if s < pos:
            s = pos
        if s >= e:
            continue
        out.append(text[pos:s])
        dropped.append(text[s:e].strip("'-" + _c(0x2019, 0x2018, 0x02BC)))
        out.append(" ")
        pos = e
    out.append(text[pos:])
    return "".join(out)


#: per language: characters already known to pass _punct unchanged (memo; letters, marks, spaces, PUNCT_OK)
_PUNCT_SAFE = {lang: set() for lang in T.PUNCT_OK}


#: Indic letters/marks newer than Unicode 13 (Python 3.9): te U+0C3C U+0C5D, kn U+0CDD U+0CF3 (only
#: these, not every unassigned Indic-block code point)
_NEW_INDIC_LETTERS = frozenset(chr(cp) for cp in (0x0C3C, 0x0C5D, 0x0CDD, 0x0CF3))


def _is_text_char(ch: str) -> bool:
    """A letter or mark. The Indic letters/marks that this Python's Unicode may not know yet
    (``_NEW_INDIC_LETTERS``, category Cn on Python 3.9) count as letters, so the output does not depend on the
    Python version (on 3.9 the P6 te U+0C5D was dropped as a symbol before the te script fix)."""
    return unicodedata.category(ch)[0] in "LM" or ch in _NEW_INDIC_LETTERS


def _punct(text: str, lang: str, flags: set) -> str:
    ok = T.PUNCT_OK[lang]
    safe = _PUNCT_SAFE[lang]
    new_chars = set(text) - safe
    if not new_chars:
        return text
    for ch in new_chars:
        if ch not in _ALWAYS_MAP and (ch.isspace() or _is_text_char(ch) or ch in ok):
            safe.add(ch)
    if not set(text) - safe:
        return text
    out = []
    n = len(text)
    for i, ch in enumerate(text):
        if ch in _ALWAYS_MAP:
            ch = _ALWAYS_MAP[ch]
            if ch == " " or ch in ok:
                out.append(ch)
                continue
        if ch.isspace() or _is_text_char(ch) or ch in ok:
            out.append(ch)
            continue
        target = next((t for t in _PUNCT_FALLBACK.get(ch, ()) if t in ok), None)
        if target is not None:
            out.append(target)
            continue
        flags.add("symbol_dropped")
        between = 0 < i < n - 1 and text[i - 1].isalpha() and _is_text_char(text[i + 1])
        out.append("" if ch in _APOSTROPHES and between else " ")
    return "".join(out)


def _script_fixes(text: str, lang: str) -> str:
    """te nakaara pollu. (v5 also ran the ml AU sign / dot reph here; since v6 they are dataset-mode steps
    ``ml_au_sign`` / ``ml_dot_reph``, applied by stage B and, to whatever the post-pass changed, by stage D.)"""
    if lang == "te":
        text = text.replace(_TE_NAKAARA_POLLU, _TE_NA_VIRAMA)
    return text


def _post_pass(text: str, lang: str, latin: str, flags: set, applied: list, dropped: list) -> str:
    current = _numbers(text, lang, flags, applied) if any(ch in _DIGIT_SET for ch in text) else text
    indic_drop = lang != "en" and latin == "drop"
    if indic_drop and _HAS_LATIN_RE.search(current):
        and_word = _w("and", lang)
        current = _sub_step(_CAPS_AMP_RE, lambda m: f"{_letters(m.group(1), lang)} {and_word} "
                            f"{_letters(m.group(2), lang)}", current, "inf_caps_ampersand", applied)
        new = _DOTTED_RE.sub(lambda m: _letters(m.group(1).replace(".", ""), lang), current)
        new = _ACRONYM_RE.sub(lambda m: _letters(m.group(0), lang), new)
        new = _SINGLE_CAP_RE.sub(lambda m: _letters(m.group(0), lang), new)
        if new != current:
            applied.append("inf_acronyms")
        current = new
        n_dropped = len(dropped)
        current = _drop_latin(current, dropped)
        if len(dropped) > n_dropped:
            applied.append("inf_latin_dropped")
            flags.add("latin_dropped")
    elif lang != "en" and "&" in current:  # keep mode: "Johnson & Johnson" -> "Johnson and Johnson"
        current = _KEEP_AMP_RE.sub(" and ", current)
    new = _SLASH_DASH_RE.sub("", current)
    if "&" in new:
        new = re.sub(r"\s*&\s*", " " + _w("and", lang) + " ", new)
    if "/" in new:
        new = _SLASH_WORDS_RE.sub(" " + _w("or", lang) + " ", new)
        new = re.sub(r"\s*/\s*", ", ", new)
    for sym, key in (("@", "at"), ("+", "plus"), (_c(0x00D7), "by"), ("%", "percent")):
        if sym in new:
            new = new.replace(sym, " " + _w(key, lang) + " ")
    new = new.replace("=", " ")
    if new != current:
        applied.append("inf_symbols_read")
    current = new
    current = _sub_step(_MARKUP_RE, " ", current, "inf_markup_stripped", applied)
    new = _punct(current, lang, flags)
    if new != current:
        applied.append("inf_punct_mapped")
    current = new
    if "latin_dropped" in flags or "symbol_dropped" in flags or "inf_markup_stripped" in applied:
        new = _EMPTY_BRACKETS_RE.sub(" ", current)
        new = _PUNCT_RUN_RE.sub(lambda m: m.group(1), new)
        new = _SPACE_BEFORE_PUNCT_RE.sub("", new)
        new = _LEADING_PUNCT_RE.sub("", new)
        if new != current:
            applied.append("inf_orphans_removed")
        current = new
    if lang == "te":
        new = _script_fixes(current, lang)
        if new != current:
            applied.append("inf_script_fixes")
        current = new
    return current


# ------------------------------------------------------------------ API


def normalize_for_inference(text: str, lang: str, latin: str = "drop", reading: str = "translit") -> NormalizationResult:
    """Inference-mode cleaner: ``text_char`` form with every number read, Latin spelled or dropped, symbols
    read or removed. ``latin``: ``"drop"`` (default; character models), ``"keep"`` (IPA consumers) or ``"read"``
    (Latin read in native script by ``textnorm.latin.spoken_form(text, lang, reading=reading, strict=False)``;
    ``text`` is its ``tts_text`` without a vocabulary fit; en: same as ``"keep"``). ``reading`` is used by
    ``"read"`` only (``"translit"`` or ``"latin-v1"``). This function does not alter dataset mode (``normalize_for_chars``).
    See the module docstring."""
    _check_lang(lang)
    if latin not in LATIN_MODES:
        raise ValueError(f"latin must be one of {LATIN_MODES}, got {latin!r}")
    if latin == "read":
        if lang == "en":
            latin = "keep"
        else:
            from .latin import _read_for_inference  # lazy: ``import textnorm`` never loads the reader

            return _read_for_inference(text, lang, reading)
    applied: list = []
    flags: set = set()
    dropped: list = []
    pre = _pre_pass(text, lang, latin, flags, applied, dropped)
    core = normalize_for_chars(pre, lang)
    flags.update(core.flags)
    applied.extend(core.normalization_applied)
    core_text = core.text
    if "digits_verbalized" in core.normalization_applied:
        # core's context rules saw a raw digit as the neighbour (hi/pa ``हैI 2020``: the I-danda rule
        # skips an I before a digit; a Latin gloss after a number); with the number now a word, they may fire.
        # One more pass makes core_text a normalize_for_chars fixpoint (no digit is verbalized twice).
        again = normalize_for_chars(core_text, lang)
        flags.update(again.flags)
        applied.extend(s for s in again.normalization_applied if s != "nfc")
        core_text = again.text
    post = _post_pass(core_text, lang, latin, flags, applied, dropped)
    final_text = core_text
    if post != core_text:  # (D) canonical table spellings; core_text is already a normalize_for_chars fixpoint
        final = normalize_for_chars(post, lang)
        final_text = final.text
        flags.update(final.flags)
        applied.extend(s for s in final.normalization_applied if s not in ("nfc",))
    flags.discard("numeric_unsupported")  # every number is read by (C), the fallback included
    order = FLAGS + INFERENCE_FLAGS
    return NormalizationResult(
        text=final_text,
        lang=lang,
        normalization_applied=applied,
        latin_spans=[] if lang == "en" else _LATIN_SPAN_INF_RE.findall(final_text),
        flags=[f for f in order if f in flags],
        dropped_spans=[d for d in dropped if d],
    )


# ---------------------------------------------------------------- vocabulary fit
# Public as textnorm.latin.vocab_of / fit_vocab (and lazy textnorm.vocab_of / fit_vocab). Defined here because this
# module already ships in every released runtime, which calls fit_vocab from tts/frontend/textproc.py.
#: characters a model's vocabulary may lack, mapped to the nearest pause it knows (from the v4 runtime filter)
PAUSE_LIKE = {":": ",", ";": ",", "…": ".", "–": ",", "—": ","}
_WS = re.compile(r"\s+")


def vocab_of(model_folder) -> frozenset:
    """Character vocabulary of a released model (see the module docstring for the accepted inputs)."""
    src = model_folder
    if isinstance(src, (str, os.PathLike)):
        path = os.fspath(src)
        if os.path.isdir(path):
            path = os.path.join(path, "config.json")
        with open(path, encoding="utf-8") as f:
            src = json.load(f)
    if isinstance(src, Mapping):
        if "vocab" in src:
            src = src["vocab"]
        if "symbols" not in src:
            raise ValueError("vocab_of: no vocab.symbols in the given config")
        src = src["symbols"]
    if isinstance(src, (str, bytes)) or not isinstance(src, Iterable):
        raise TypeError(f"vocab_of: unsupported input {type(model_folder).__name__}")
    return frozenset(s[2:] for s in src if isinstance(s, str) and s.startswith("c:"))


def fit_vocab(text: str, vocab) -> tuple:
    """``(fitted_text, removed_chars)``: ``text`` mapped onto the characters in ``vocab`` (runtime filter)."""
    out, removed = [], set()
    for ch in text:
        if ch in vocab or ch == " ":
            out.append(ch)
        elif PAUSE_LIKE.get(ch) and PAUSE_LIKE[ch] in vocab:
            out.append(PAUSE_LIKE[ch])
        else:
            removed.add(ch)
            out.append(" ")
    return _WS.sub(" ", "".join(out)).strip(), tuple(sorted(removed))
