from __future__ import annotations

import re

_MALAYALAM_RE = re.compile(r"[\u0D00-\u0D7F]+")
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]+")

# Malayalam tables
_ML_VOWELS = {
    "അ": "a",
    "ആ": "aa",
    "ഇ": "i",
    "ഈ": "ee",
    "ഉ": "u",
    "ഊ": "oo",
    "ഋ": "ru",
    "എ": "e",
    "ഏ": "e",
    "ഐ": "ai",
    "ഒ": "o",
    "ഓ": "o",
    "ഔ": "au",
}

_ML_CONSONANTS = {
    "ക": "k",
    "ഖ": "kh",
    "ഗ": "g",
    "ഘ": "gh",
    "ങ": "ng",
    "ച": "ch",
    "ഛ": "chh",
    "ജ": "j",
    "ഝ": "jh",
    "ഞ": "nj",
    "ട": "t",
    "ഠ": "th",
    "ഡ": "d",
    "ഢ": "dh",
    "ണ": "n",
    "ത": "th",
    "ഥ": "th",
    "ദ": "d",
    "ധ": "dh",
    "ന": "n",
    "പ": "p",
    "ഫ": "ph",
    "ബ": "b",
    "ഭ": "bh",
    "മ": "m",
    "യ": "y",
    "ര": "r",
    "ല": "l",
    "വ": "v",
    "ശ": "sh",
    "ഷ": "sh",
    "സ": "s",
    "ഹ": "h",
    "ള": "l",
    "ഴ": "zh",
    "റ": "r",
}

_ML_VOWEL_SIGNS = {
    "ാ": "aa",
    "ി": "i",
    "ീ": "ee",
    "ു": "u",
    "ൂ": "oo",
    "ൃ": "ru",
    "െ": "e",
    "േ": "e",
    "ൈ": "ai",
    "ൊ": "o",
    "ോ": "o",
    "ൌ": "au",
    "ൗ": "au",
}

_ML_CHILLU = {
    "ൺ": "n",
    "ൻ": "n",
    "ർ": "r",
    "ൽ": "l",
    "ൾ": "l",
    "ൿ": "k",
}

_ML_VIRAMA = "്"
_ML_ZWNJ = "\u200c"
_ML_ZWJ = "\u200d"

# Common Malayalam conjunct overrides (cons1 + virama + cons2 -> onset romanization)
_ML_CLUSTERS = {
    ("ങ", "ക"): "nk",
    ("ങ", "ങ"): "ng",
    ("ഞ", "ച"): "nch",
    ("ഞ", "ഞ"): "nj",
    ("ണ", "ട"): "nd",
    ("ന", "ത"): "nth",
    ("ന", "ദ"): "nd",
    ("ന", "റ"): "nt",
    ("മ", "പ"): "mp",
    ("റ", "റ"): "tt",
    ("ക", "ഷ"): "ksh",
    ("ത", "ത"): "tth",
    ("ച", "ച"): "ch",
}


def malayalam_word_to_manglish(word: str) -> str:
    """Convert a single Malayalam script token into phonetic Manglish."""
    chars = [c for c in word if c not in (_ML_ZWNJ, _ML_ZWJ)]
    out: list[str] = []
    i = 0
    n = len(chars)

    while i < n:
        ch = chars[i]

        if ch in _ML_CHILLU:
            out.append(_ML_CHILLU[ch])
            i += 1
            continue

        if ch in _ML_VOWELS:
            out.append(_ML_VOWELS[ch])
            i += 1
            continue

        if ch == "ം":
            out.append("m")
            i += 1
            continue

        if ch == "ഃ":
            out.append("h")
            i += 1
            continue

        if ch in _ML_CONSONANTS:
            # Check consonant + virama + consonant cluster overrides.
            if (
                i + 2 < n
                and chars[i + 1] == _ML_VIRAMA
                and chars[i + 2] in _ML_CONSONANTS
            ):
                pair = (ch, chars[i + 2])
                if pair in _ML_CLUSTERS:
                    out.append(_ML_CLUSTERS[pair])
                    i += 2
                    # Advance over the second consonant's vowel / virama below
                    ch = chars[i]
                    if i + 1 < n and chars[i + 1] in _ML_VOWEL_SIGNS:
                        out.append(_ML_VOWEL_SIGNS[chars[i + 1]])
                        i += 2
                        continue
                    if i + 1 < n and chars[i + 1] == _ML_VIRAMA:
                        if i + 2 == n:
                            out.append("u")
                            i += 2
                            continue
                        i += 2
                        continue
                    out.append("a")
                    i += 1
                    continue

                # Geminated ട (ട്ട) -> tt
                if ch == "ട" and chars[i + 2] == "ട":
                    out.append("t")
                    i += 2
                    continue

                # General consonant cluster: suppress inherent 'a' on first consonant.
                out.append(_ML_CONSONANTS[ch])
                i += 2
                continue

            # Intervocalic/word-final single 'ട' in Malayalam sounds like 'd' (kudukku, naadu),
            # whereas word-initial or geminated 'ട' sounds like 't'.
            if ch == "ട" and i > 0 and chars[i - 1] != _ML_VIRAMA:
                out.append("d")
            else:
                out.append(_ML_CONSONANTS[ch])

            if i + 1 < n and chars[i + 1] in _ML_VOWEL_SIGNS:
                out.append(_ML_VOWEL_SIGNS[chars[i + 1]])
                i += 2
                continue

            if i + 1 < n and chars[i + 1] == _ML_VIRAMA:
                if i + 2 == n:
                    # Word-final chandrakkala (samvruthokaram) sounds like short 'u'.
                    out.append("u")
                i += 2
                continue

            out.append("a")
            i += 1
            continue

        if ch in _ML_VOWEL_SIGNS:
            out.append(_ML_VOWEL_SIGNS[ch])
            i += 1
            continue

        if ch == _ML_VIRAMA:
            i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out)


# Devanagari / Hindi tables
_HI_NUKTA = "़"
_HI_HALANT = "्"

_HI_VOWELS = {
    "अ": "a",
    "आ": "aa",
    "इ": "i",
    "ई": "ee",
    "उ": "u",
    "ऊ": "oo",
    "ऋ": "ri",
    "ए": "e",
    "ऐ": "ai",
    "ओ": "o",
    "औ": "au",
}

_HI_CONSONANTS = {
    "क": "k",
    "ख": "kh",
    "ग": "g",
    "घ": "gh",
    "ङ": "ng",
    "च": "ch",
    "छ": "chh",
    "ज": "j",
    "झ": "jh",
    "ञ": "ny",
    "ट": "t",
    "ठ": "th",
    "ड": "d",
    "ढ": "dh",
    "ण": "n",
    "त": "t",
    "थ": "th",
    "द": "d",
    "ध": "dh",
    "न": "n",
    "प": "p",
    "फ": "ph",
    "ब": "b",
    "भ": "bh",
    "म": "m",
    "य": "y",
    "र": "r",
    "ल": "l",
    "व": "v",
    "श": "sh",
    "ष": "sh",
    "स": "s",
    "ह": "h",
}

_HI_NUKTA_CONSONANTS = {
    "क": "q",
    "ख": "kh",
    "ग": "gh",
    "ज": "z",
    "ड": "r",
    "ढ": "rh",
    "फ": "f",
    "य": "y",
}

_HI_VOWEL_SIGNS = {
    "ा": "aa",
    "ि": "i",
    "ी": "ee",
    "ु": "u",
    "ू": "oo",
    "ृ": "ri",
    "े": "e",
    "ै": "ai",
    "ो": "o",
    "ौ": "au",
}

_HI_LABIALS = {"प", "फ", "ब", "भ", "म"}


def hindi_word_to_hinglish(word: str) -> str:
    """Convert a single Devanagari/Hindi token into natural Hinglish with schwa deletion."""
    # Parse into syllable-like units so we can apply natural Hindi schwa deletion.
    units: list[dict[str, object]] = []
    i = 0
    n = len(word)

    while i < n:
        ch = word[i]

        if ch in _HI_VOWELS:
            units.append({
                "kind": "vowel",
                "text": _HI_VOWELS[ch],
                "explicit_vowel": True,
                "halant": False,
                "conjunct": False,
            })
            i += 1
            continue

        if ch in _HI_CONSONANTS:
            base = ch
            onset = _HI_CONSONANTS[ch]
            i += 1
            if i < n and word[i] == _HI_NUKTA:
                onset = _HI_NUKTA_CONSONANTS.get(base, onset)
                i += 1

            # Special Devanagari conjuncts.
            if (
                i + 1 < n
                and word[i] == _HI_HALANT
                and base == "क"
                and word[i + 1] == "ष"
            ):
                onset = "ksh"
                i += 2
            elif (
                i + 1 < n
                and word[i] == _HI_HALANT
                and base == "ज"
                and word[i + 1] == "ञ"
            ):
                onset = "gy"
                i += 2
            elif (
                i + 1 < n
                and word[i] == _HI_HALANT
                and base == "श"
                and word[i + 1] == "र"
            ):
                onset = "shr"
                i += 2

            halant = False
            vowel_sign = None
            vowel_char = None

            if i < n and word[i] == _HI_HALANT:
                halant = True
                i += 1
            elif i < n and word[i] in _HI_VOWEL_SIGNS:
                vowel_char = word[i]
                vowel_sign = _HI_VOWEL_SIGNS[vowel_char]
                i += 1

            units.append({
                "kind": "cons",
                "base": base,
                "onset": onset,
                "halant": halant,
                "vowel_sign": vowel_sign,
                "vowel_char": vowel_char,
                "explicit_vowel": vowel_sign is not None,
            })
            continue

        if ch in ("ं", "ँ"):
            next_ch = word[i + 1] if i + 1 < n else ""
            nasal = "m" if next_ch in _HI_LABIALS else "n"
            units.append({
                "kind": "nasal",
                "text": nasal,
                "explicit_vowel": False,
                "halant": False,
            })
            i += 1
            continue

        if ch == "ः":
            units.append({
                "kind": "visarga",
                "text": "h",
                "explicit_vowel": False,
                "halant": False,
            })
            i += 1
            continue

        units.append({
            "kind": "other",
            "text": ch,
            "explicit_vowel": False,
            "halant": False,
        })
        i += 1

    # Render with Hindi schwa deletion and natural word-final vowel adjustments.
    out: list[str] = []
    cons_count = sum(1 for u in units if u["kind"] == "cons")

    for idx, unit in enumerate(units):
        kind = unit["kind"]
        if kind != "cons":
            out.append(str(unit["text"]))
            continue

        onset = str(unit["onset"])
        out.append(onset)

        if unit["halant"]:
            continue

        is_last_syllable = not any(
            u["kind"] in ("cons", "vowel") for u in units[idx + 1 :]
        )

        if unit["vowel_sign"] is not None:
            vowel = str(unit["vowel_sign"])
            # Natural Hinglish: word-final 'ा' -> 'a' (tera, duniya), word-final 'ी' -> 'i' (zindagi).
            if is_last_syllable:
                if unit["vowel_char"] == "ा" and cons_count >= 1:
                    vowel = "a"
                elif unit["vowel_char"] == "ी":
                    vowel = "i"
            out.append(vowel)
            continue

        # Inherent schwa ('a'): apply Hindi schwa deletion rules.
        prev_unit = units[idx - 1] if idx > 0 else None
        next_unit = units[idx + 1] if idx + 1 < len(units) else None

        # Word-final schwa is dropped in multi-syllable words unless preceded by halant conjunct.
        if is_last_syllable:
            if idx > 0 and not (prev_unit and prev_unit.get("halant")):
                continue
            out.append("a")
            continue

        # Medial schwa deletion: drop inherent 'a' when sandwiched between an explicit vowel
        # (or onset-less schwa) and a following syllable that has an explicit vowel.
        prev_has_vowel = bool(
            prev_unit
            and prev_unit["kind"] in ("cons", "vowel")
            and not prev_unit.get("halant")
        )
        next_has_explicit_vowel = bool(
            next_unit
            and next_unit["kind"] == "cons"
            and next_unit.get("explicit_vowel")
            and not next_unit.get("halant")
        )
        if (
            idx >= 1
            and prev_has_vowel
            and next_has_explicit_vowel
            and not (prev_unit and prev_unit.get("halant"))
        ):
            continue

        out.append("a")

    return "".join(out)


def detect_script(text: str | None) -> str:
    """Detect whether text contains Malayalam, Hindi/Devanagari, mixed, or Latin script."""
    if not text:
        return "latin"
    has_ml = bool(_MALAYALAM_RE.search(text))
    has_hi = bool(_DEVANAGARI_RE.search(text))
    if has_ml and has_hi:
        return "mixed"
    if has_ml:
        return "malayalam"
    if has_hi:
        return "hindi"
    return "latin"


def romanize_text(text: str | None) -> str | None:
    """Romanize Malayalam to Manglish and Hindi/Devanagari to Hinglish, preserving other text."""
    if text is None:
        return None
    if not text:
        return ""

    result = _MALAYALAM_RE.sub(
        lambda m: malayalam_word_to_manglish(m.group(0)),
        text,
    )
    result = _DEVANAGARI_RE.sub(
        lambda m: hindi_word_to_hinglish(m.group(0)),
        result,
    )
    return result
