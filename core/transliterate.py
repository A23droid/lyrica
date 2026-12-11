from __future__ import annotations

import re

_MALAYALAM_RE = re.compile(r"[\u0D00-\u0D7F]+")
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]+")
_TAMIL_RE = re.compile(r"[\u0B80-\u0BFF]+")
_GURMUKHI_RE = re.compile(r"[\u0A00-\u0A7F]+")
_TELUGU_RE = re.compile(r"[\u0C00-\u0C7F]+")
_KANNADA_RE = re.compile(r"[\u0C80-\u0CFF]+")
_BENGALI_RE = re.compile(r"[\u0980-\u09FF]+")
_GUJARATI_RE = re.compile(r"[\u0A80-\u0AFF]+")
_ORIYA_RE = re.compile(r"[\u0B00-\u0B7F]+")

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


# Tamil tables and phonetic transliteration
_TA_PULLI = "்"
_TA_VOWELS = {
    "அ": "a",
    "ஆ": "aa",
    "இ": "i",
    "ஈ": "ee",
    "உ": "u",
    "ஊ": "oo",
    "எ": "e",
    "ஏ": "e",
    "ஐ": "ai",
    "ஒ": "o",
    "ஓ": "o",
    "ஔ": "au",
}
_TA_CONSONANTS = {
    "க": "k",
    "ங": "ng",
    "ச": "ch",
    "ஞ": "nj",
    "ட": "t",
    "ண": "n",
    "த": "th",
    "ந": "n",
    "ன": "n",
    "ப": "p",
    "ம": "m",
    "ய": "y",
    "ர": "r",
    "ற": "r",
    "ல": "l",
    "ள": "l",
    "ழ": "zh",
    "வ": "v",
    "ஜ": "j",
    "ஷ": "sh",
    "ஸ": "s",
    "ஹ": "h",
}
_TA_VOWEL_SIGNS = {
    "ா": "aa",
    "ி": "i",
    "ீ": "ee",
    "ு": "u",
    "ூ": "oo",
    "ெ": "e",
    "ே": "e",
    "ை": "ai",
    "ொ": "o",
    "ோ": "o",
    "ௌ": "au",
}
_TA_NASAL_STOP_VOICE = {
    "ங": ("க", "ng", "g"),
    "ஞ": ("ச", "nj", "j"),
    "ண": ("ட", "n", "d"),
    "ந": ("த", "n", "dh"),
    "ன": ("ற", "n", "dr"),
    "ம": ("ப", "m", "b"),
}
_TA_INTERVOCALIC_VOICE = {
    "க": "g",
    "ட": "d",
    "த": "dh",
    "ப": "b",
}


def tamil_word_to_latin(word: str) -> str:
    """Convert a single Tamil script token into readable phonetic Latin script."""
    chars = [c for c in word if c not in (_ML_ZWNJ, _ML_ZWJ)]
    out: list[str] = []
    i = 0
    n = len(chars)

    while i < n:
        ch = chars[i]

        if ch in _TA_VOWELS:
            out.append(_TA_VOWELS[ch])
            i += 1
            continue

        if ch == "ஃ":
            out.append("k")
            i += 1
            continue

        if ch == "ஂ":
            out.append("m")
            i += 1
            continue

        if ch in _TA_CONSONANTS:
            # Handle nasal + pulli + homorganic stop (ங்க -> ngg/ng, ந்த -> ndh, ம்ப -> mb, ன்ற -> ndr)
            if (
                i + 2 < n
                and chars[i + 1] == _TA_PULLI
                and ch in _TA_NASAL_STOP_VOICE
                and chars[i + 2] == _TA_NASAL_STOP_VOICE[ch][0]
            ):
                _, nasal_txt, stop_txt = _TA_NASAL_STOP_VOICE[ch]
                out.append(nasal_txt)
                if ch != "ங":
                    out.append(stop_txt)
                i += 2
                # Advance over the stop's vowel/pulli
                if i + 1 < n and chars[i + 1] in _TA_VOWEL_SIGNS:
                    out.append(_TA_VOWEL_SIGNS[chars[i + 1]])
                    i += 2
                elif i + 1 < n and chars[i + 1] == _TA_PULLI:
                    i += 2
                else:
                    out.append("a")
                    i += 1
                continue

            # Geminated ற்ற -> tr
            if (
                i + 2 < n
                and chars[i + 1] == _TA_PULLI
                and ch == "ற"
                and chars[i + 2] == "ற"
            ):
                out.append("tr")
                i += 2
                if i + 1 < n and chars[i + 1] in _TA_VOWEL_SIGNS:
                    out.append(_TA_VOWEL_SIGNS[chars[i + 1]])
                    i += 2
                elif i + 1 < n and chars[i + 1] == _TA_PULLI:
                    i += 2
                else:
                    out.append("a")
                    i += 1
                continue

            # Special conjunct க்ஷ -> ksh
            if (
                i + 2 < n
                and chars[i + 1] == _TA_PULLI
                and ch == "க"
                and chars[i + 2] == "ஷ"
            ):
                out.append("ksh")
                i += 2
                if i + 1 < n and chars[i + 1] in _TA_VOWEL_SIGNS:
                    out.append(_TA_VOWEL_SIGNS[chars[i + 1]])
                    i += 2
                elif i + 1 < n and chars[i + 1] == _TA_PULLI:
                    i += 2
                else:
                    out.append("a")
                    i += 1
                continue

            # Geminated stop (e.g. க்க -> kk, த்த -> tth, ச்ச -> chch): keep unvoiced first half
            is_geminate_first = (
                i + 2 < n and chars[i + 1] == _TA_PULLI and chars[i + 2] == ch
            )
            is_geminate_second = (
                i >= 2 and chars[i - 1] == _TA_PULLI and chars[i - 2] == ch
            )
            has_pulli = i + 1 < n and chars[i + 1] == _TA_PULLI
            is_intervocalic = (
                i > 0
                and not has_pulli
                and not is_geminate_second
                and chars[i - 1] != _TA_PULLI
            )

            if ch == "ச" and i == 0 and not has_pulli:
                onset = "s"
            elif is_intervocalic and ch in _TA_INTERVOCALIC_VOICE:
                onset = _TA_INTERVOCALIC_VOICE[ch]
            elif is_geminate_first:
                onset = _TA_CONSONANTS[ch]
            else:
                onset = _TA_CONSONANTS[ch]

            out.append(onset)
            if has_pulli:
                i += 2
            elif i + 1 < n and chars[i + 1] in _TA_VOWEL_SIGNS:
                out.append(_TA_VOWEL_SIGNS[chars[i + 1]])
                i += 2
            else:
                out.append("a")
                i += 1
            continue

        if ch in _TA_VOWEL_SIGNS:
            out.append(_TA_VOWEL_SIGNS[ch])
            i += 1
            continue

        if ch == _TA_PULLI:
            i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out)


# Gurmukhi / Punjabi tables
_PA_HALANT = "੍"
_PA_NUKTA = "਼"
_PA_ADDAK = "ੱ"
_PA_VOWELS = {
    "ਅ": "a",
    "ਆ": "aa",
    "ਇ": "i",
    "ਈ": "ee",
    "ਉ": "u",
    "ਊ": "oo",
    "ਏ": "e",
    "ਐ": "ai",
    "ਓ": "o",
    "ਔ": "au",
}
_PA_CONSONANTS = {
    "ਕ": "k",
    "ਖ": "kh",
    "ਗ": "g",
    "ਘ": "gh",
    "ਙ": "ng",
    "ਚ": "ch",
    "ਛ": "chh",
    "ਜ": "j",
    "ਝ": "jh",
    "ਞ": "nj",
    "ਟ": "t",
    "ਠ": "th",
    "ਡ": "d",
    "ਢ": "dh",
    "ਣ": "n",
    "ਤ": "t",
    "ਥ": "th",
    "ਦ": "d",
    "ਧ": "dh",
    "ਨ": "n",
    "ਪ": "p",
    "ਫ": "ph",
    "ਬ": "b",
    "ਭ": "bh",
    "ਮ": "m",
    "ਯ": "y",
    "ਰ": "r",
    "ਲ": "l",
    "ਵ": "v",
    "ਸ": "s",
    "ਹ": "h",
    "ੜ": "r",
}
_PA_NUKTA_CONSONANTS = {
    "ਸ": "sh",
    "ਖ": "kh",
    "ਗ": "gh",
    "ਜ": "z",
    "ਫ": "f",
    "ਲ": "l",
}
_PA_VOWEL_SIGNS = {
    "ਾ": "aa",
    "ਿ": "i",
    "ੀ": "ee",
    "ੁ": "u",
    "ੂ": "oo",
    "ੇ": "e",
    "ੈ": "ai",
    "ੋ": "o",
    "ਔ": "au",
    "ੌ": "au",
}
_PA_LABIALS = {"ਪ", "ਫ", "ਬ", "ਭ", "ਮ"}


def _gurmukhi_geminate_prefix(onset: str) -> str:
    """Return consonant doubling prefix for Gurmukhi addak (e.g. kh -> k, chh -> c, k -> k)."""
    if not onset:
        return ""
    if onset.startswith("ch"):
        return "c"
    return onset[0]


def punjabi_word_to_latin(word: str) -> str:
    """Convert a single Gurmukhi/Punjabi token into readable phonetic Latin script."""
    units: list[dict[str, object]] = []
    i = 0
    n = len(word)
    double_next = False

    while i < n:
        ch = word[i]

        if ch == _PA_ADDAK:
            double_next = True
            i += 1
            continue

        if ch in _PA_VOWELS:
            units.append({
                "kind": "vowel",
                "text": _PA_VOWELS[ch],
                "explicit_vowel": True,
                "halant": False,
            })
            double_next = False
            i += 1
            continue

        if ch in _PA_CONSONANTS:
            base = ch
            onset = _PA_CONSONANTS[ch]
            i += 1
            if i < n and word[i] == _PA_NUKTA:
                onset = _PA_NUKTA_CONSONANTS.get(base, onset)
                i += 1

            geminated = False
            if double_next:
                onset = _gurmukhi_geminate_prefix(onset) + onset
                double_next = False
                geminated = True

            halant = False
            vowel_sign = None
            vowel_char = None
            if i < n and word[i] == _PA_HALANT:
                halant = True
                i += 1
            elif i < n and word[i] in _PA_VOWEL_SIGNS:
                vowel_char = word[i]
                vowel_sign = _PA_VOWEL_SIGNS[vowel_char]
                i += 1

            units.append({
                "kind": "cons",
                "base": base,
                "onset": onset,
                "halant": halant,
                "geminated": geminated,
                "vowel_sign": vowel_sign,
                "vowel_char": vowel_char,
                "explicit_vowel": vowel_sign is not None,
            })
            continue

        if ch in ("ੰ", "ਂ"):
            next_ch = word[i + 1] if i + 1 < n else ""
            nasal = "m" if next_ch in _PA_LABIALS else "n"
            units.append({
                "kind": "nasal",
                "text": nasal,
                "explicit_vowel": False,
                "halant": False,
            })
            i += 1
            continue

        if ch == "ਃ":
            units.append({"kind": "visarga", "text": "h", "explicit_vowel": False, "halant": False})
            i += 1
            continue

        # Vowel bearers ੳ, ੲ with vowel signs handled via standalone signs below
        if ch in ("ੳ", "ੲ"):
            i += 1
            continue

        if ch in _PA_VOWEL_SIGNS:
            units.append({
                "kind": "vowel",
                "text": _PA_VOWEL_SIGNS[ch],
                "explicit_vowel": True,
                "halant": False,
            })
            i += 1
            continue

        units.append({"kind": "other", "text": ch, "explicit_vowel": False, "halant": False})
        double_next = False
        i += 1

    out: list[str] = []
    for idx, unit in enumerate(units):
        if unit["kind"] != "cons":
            out.append(str(unit["text"]))
            continue

        out.append(str(unit["onset"]))
        if unit["halant"]:
            continue

        is_last_syllable = not any(
            u["kind"] in ("cons", "vowel") for u in units[idx + 1 :]
        )
        if unit["vowel_sign"] is not None:
            vowel = str(unit["vowel_sign"])
            next_unit = units[idx + 1] if idx + 1 < len(units) else None
            if unit["vowel_char"] == "ੀ" and next_unit and next_unit["kind"] == "vowel":
                vowel = "iy"
            elif is_last_syllable and unit["vowel_char"] == "ੀ":
                vowel = "i"
            out.append(vowel)
            continue

        prev_unit = units[idx - 1] if idx > 0 else None
        next_unit = units[idx + 1] if idx + 1 < len(units) else None
        if is_last_syllable:
            if idx > 0 and not (prev_unit and prev_unit.get("halant")):
                continue
            out.append("a")
            continue

        prev_has_vowel = bool(
            prev_unit and prev_unit["kind"] in ("cons", "vowel") and not prev_unit.get("halant")
        )
        next_has_explicit_vowel = bool(
            next_unit
            and next_unit["kind"] == "cons"
            and next_unit.get("explicit_vowel")
            and not next_unit.get("halant")
            and not next_unit.get("geminated")
        )
        if idx >= 1 and prev_has_vowel and next_has_explicit_vowel and not (prev_unit and prev_unit.get("halant")):
            continue

        out.append("a")

    return "".join(out)


# Generic Indic abugida transliteration for Telugu, Kannada, Bengali, Gujarati, Oriya
def _build_indic_table(
    base_cp: int,
    *,
    e_long: str = "e",
    o_long: str = "o",
    va: str = "v",
    drop_final_schwa: bool = False,
) -> dict[str, object]:
    vowels = {
        chr(base_cp + 0x05): "a",
        chr(base_cp + 0x06): "aa",
        chr(base_cp + 0x07): "i",
        chr(base_cp + 0x08): "ee",
        chr(base_cp + 0x09): "u",
        chr(base_cp + 0x0A): "oo",
        chr(base_cp + 0x0B): "ri",
        chr(base_cp + 0x0E): "e",
        chr(base_cp + 0x0F): e_long,
        chr(base_cp + 0x10): "ai",
        chr(base_cp + 0x12): "o",
        chr(base_cp + 0x13): o_long,
        chr(base_cp + 0x14): "au",
    }
    consonants = {
        chr(base_cp + 0x15): "k",
        chr(base_cp + 0x16): "kh",
        chr(base_cp + 0x17): "g",
        chr(base_cp + 0x18): "gh",
        chr(base_cp + 0x19): "ng",
        chr(base_cp + 0x1A): "ch",
        chr(base_cp + 0x1B): "chh",
        chr(base_cp + 0x1C): "j",
        chr(base_cp + 0x1D): "jh",
        chr(base_cp + 0x1E): "ny",
        chr(base_cp + 0x1F): "t",
        chr(base_cp + 0x20): "th",
        chr(base_cp + 0x21): "d",
        chr(base_cp + 0x22): "dh",
        chr(base_cp + 0x23): "n",
        chr(base_cp + 0x24): "t",
        chr(base_cp + 0x25): "th",
        chr(base_cp + 0x26): "d",
        chr(base_cp + 0x27): "dh",
        chr(base_cp + 0x28): "n",
        chr(base_cp + 0x29): "n",
        chr(base_cp + 0x2A): "p",
        chr(base_cp + 0x2B): "ph",
        chr(base_cp + 0x2C): "b",
        chr(base_cp + 0x2D): "bh",
        chr(base_cp + 0x2E): "m",
        chr(base_cp + 0x2F): "y",
        chr(base_cp + 0x30): "r",
        chr(base_cp + 0x31): "r",
        chr(base_cp + 0x32): "l",
        chr(base_cp + 0x33): "l",
        chr(base_cp + 0x34): "zh",
        chr(base_cp + 0x35): va,
        chr(base_cp + 0x36): "sh",
        chr(base_cp + 0x37): "sh",
        chr(base_cp + 0x38): "s",
        chr(base_cp + 0x39): "h",
    }
    vowel_signs = {
        chr(base_cp + 0x3E): "aa",
        chr(base_cp + 0x3F): "i",
        chr(base_cp + 0x40): "ee",
        chr(base_cp + 0x41): "u",
        chr(base_cp + 0x42): "oo",
        chr(base_cp + 0x43): "ri",
        chr(base_cp + 0x46): "e",
        chr(base_cp + 0x47): e_long,
        chr(base_cp + 0x48): "ai",
        chr(base_cp + 0x4A): "o",
        chr(base_cp + 0x4B): o_long,
        chr(base_cp + 0x4C): "au",
    }
    return {
        "vowels": vowels,
        "consonants": consonants,
        "vowel_signs": vowel_signs,
        "virama": chr(base_cp + 0x4D),
        "anusvara": chr(base_cp + 0x02),
        "chandrabindu": chr(base_cp + 0x01),
        "visarga": chr(base_cp + 0x03),
        "nukta": chr(base_cp + 0x3C),
        "drop_final_schwa": drop_final_schwa,
    }


_TELUGU_TABLE = _build_indic_table(0x0C00, e_long="e", o_long="o", va="v", drop_final_schwa=False)
_KANNADA_TABLE = _build_indic_table(0x0C80, e_long="e", o_long="o", va="v", drop_final_schwa=False)
_BENGALI_TABLE = _build_indic_table(0x0980, e_long="e", o_long="o", va="b", drop_final_schwa=True)
_BENGALI_TABLE["consonants"].update({"য়": "y", "ড়": "r", "ঢ়": "rh", "ৎ": "t"})  # type: ignore[union-attr]
_GUJARATI_TABLE = _build_indic_table(0x0A80, e_long="e", o_long="o", va="v", drop_final_schwa=True)
_ORIYA_TABLE = _build_indic_table(0x0B00, e_long="e", o_long="o", va="b", drop_final_schwa=False)


def _indic_word_to_latin(word: str, table: dict[str, object]) -> str:
    """Convert an Indic abugida word into readable phonetic Latin script."""
    vowels: dict[str, str] = table["vowels"]  # type: ignore[assignment]
    consonants: dict[str, str] = table["consonants"]  # type: ignore[assignment]
    vowel_signs: dict[str, str] = table["vowel_signs"]  # type: ignore[assignment]
    virama: str = table["virama"]  # type: ignore[assignment]
    anusvara: str = table["anusvara"]  # type: ignore[assignment]
    chandrabindu: str = table["chandrabindu"]  # type: ignore[assignment]
    visarga: str = table["visarga"]  # type: ignore[assignment]
    nukta: str = table["nukta"]  # type: ignore[assignment]
    drop_final_schwa: bool = bool(table["drop_final_schwa"])

    chars = [c for c in word if c not in (_ML_ZWNJ, _ML_ZWJ)]
    out: list[str] = []
    i = 0
    n = len(chars)

    while i < n:
        ch = chars[i]

        if ch in vowels:
            out.append(vowels[ch])
            i += 1
            continue

        if ch in (anusvara, chandrabindu):
            out.append("n")
            i += 1
            continue

        if ch == visarga:
            out.append("h")
            i += 1
            continue

        if ch in consonants:
            out.append(consonants[ch])
            i += 1
            if i < n and chars[i] == nukta:
                i += 1
            if i < n and chars[i] == virama:
                i += 1
            elif i < n and chars[i] in vowel_signs:
                out.append(vowel_signs[chars[i]])
                i += 1
            else:
                has_more_letters = any(c in consonants or c in vowels for c in chars[i:])
                if has_more_letters or not drop_final_schwa or len(out) == 1:
                    out.append("a")
            continue

        if ch in vowel_signs:
            out.append(vowel_signs[ch])
            i += 1
            continue

        if ch in (virama, nukta):
            i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out)


_SCRIPT_DETECTORS: list[tuple[str, re.Pattern[str]]] = [
    ("malayalam", _MALAYALAM_RE),
    ("hindi", _DEVANAGARI_RE),
    ("tamil", _TAMIL_RE),
    ("punjabi", _GURMUKHI_RE),
    ("telugu", _TELUGU_RE),
    ("kannada", _KANNADA_RE),
    ("bengali", _BENGALI_RE),
    ("gujarati", _GUJARATI_RE),
    ("odia", _ORIYA_RE),
]


def detect_script(text: str | None) -> str:
    """Detect whether text contains Indic non-Latin script(s), mixed scripts, or Latin."""
    if not text:
        return "latin"
    matched = [name for name, pattern in _SCRIPT_DETECTORS if pattern.search(text)]
    if not matched:
        return "latin"
    if len(matched) > 1:
        return "mixed"
    return matched[0]


def romanize_text(text: str | None) -> str | None:
    """Transliterate supported non-Latin scripts into phonetic Latin script without translating."""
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
    result = _TAMIL_RE.sub(
        lambda m: tamil_word_to_latin(m.group(0)),
        result,
    )
    result = _GURMUKHI_RE.sub(
        lambda m: punjabi_word_to_latin(m.group(0)),
        result,
    )
    for pattern, table in (
        (_TELUGU_RE, _TELUGU_TABLE),
        (_KANNADA_RE, _KANNADA_TABLE),
        (_BENGALI_RE, _BENGALI_TABLE),
        (_GUJARATI_RE, _GUJARATI_TABLE),
        (_ORIYA_RE, _ORIYA_TABLE),
    ):
        result = pattern.sub(
            lambda m, tbl=table: _indic_word_to_latin(m.group(0), tbl),
            result,
        )
    return result
