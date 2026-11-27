from __future__ import annotations

import re
import unicodedata


_BRANDING_SUFFIX_RE = re.compile(
    r"\s*[|–—-]\s*(?:YouTube Music|YouTube)\s*$",
    re.IGNORECASE,
)

_NOISE_BRACKET_RE = re.compile(
    r"\s*[\(\[]\s*(?:"
    r"(?:official\s+)?(?:music\s+)?(?:lyric(?:s|al)?\s*)?video"
    r"|(?:official\s+)?(?:full\s+)?(?:lyric(?:s|al)?\s*)?audio"
    r"|lyric(?:s|al)?"
    r"|with\s+lyrics"
    r"|animation"
    r"|visualizer"
    r"|video\s+song"
    r"|full\s+(?:video\s+)?song"
    r"|4k(?:\s+remaster(?:ed)?)?"
    r"|hd"
    r"|hq"
    r"|remaster(?:ed)?(?:\s+\d{4})?"
    r"|\d{4}\s+remaster(?:ed)?"
    r"|from\s+[\"“”'‘’].*?[\"“”'‘’]"
    r"|from\s+the\s+.*"
    r"|slowed(?:\s*[\+&]\s*reverb)?"
    r"|reverb"
    r"|sped\s+up"
    r"|karaoke"
    r"|8d\s+audio"
    r"|bass\s+boosted"
    r")\s*[\)\]]",
    re.IGNORECASE,
)

_FEAT_BRACKET_RE = re.compile(
    r"\s*[\(\[]\s*(?:feat\.?|ft\.?|featuring)\s+([^\)\]]+)[\)\]]",
    re.IGNORECASE,
)

_FEAT_INLINE_RE = re.compile(
    r"\s+(?:feat\.?|ft\.?|featuring)\s+(.+)$",
    re.IGNORECASE,
)

_TRAILING_NOISE_RE = re.compile(
    r"\s*(?:\||//|[-–—])\s*(?:"
    r"official\s+(?:music\s+)?(?:video|audio|lyric(?:s)?\s+video)"
    r"|lyric(?:s)?\s+video"
    r"|full\s+(?:video\s+)?song"
    r"|with\s+lyrics"
    r"|lyrics"
    r")\s*$",
    re.IGNORECASE,
)

_TOPIC_SUFFIX_RE = re.compile(r"\s*-\s*Topic\s*$", re.IGNORECASE)

_NOISE_ARTIST_RE = re.compile(
    r"(?:\blyrics?\b|\blyrixa\b|\blyrical\b|\bvevo\b|\bofficial\b"
    r"|\brecords?\b|\bmusi[ck]\b|\bmuzik\w*|\bchannel\b|\bsongs?\b"
    r"|\bt-series\b|\bsony\s*music\b|\bzee\s*music\b|\bsaregama\b"
    r"|\btimes\s*music\b|\bentertainment\b|\bstudios?\b|\bproductions?\b"
    r"|\bmedia\b|\bcreations?\b|\btunes?\b|\bmelodies\b|\bvideos?\b"
    r"|\bfilms?\b|\bsoundtracks?\b)",
    re.IGNORECASE,
)

_DASH_SPLIT_RE = re.compile(r"\s+[-–—]\s+")


def clean_track_title(value: object) -> str:
    """Remove YouTube branding accidentally appended to a track title."""
    title = str(value or "").strip()
    title = _BRANDING_SUFFIX_RE.sub("", title)
    return " ".join(title.split())


def clean_artist_name(value: object) -> str:
    """Normalize an artist or channel name, stripping '- Topic' suffixes."""
    artist = str(value or "").strip()
    artist = _TOPIC_SUFFIX_RE.sub("", artist)
    return " ".join(artist.split())


def clean_artist_list(value: object) -> list[str]:
    """Normalize a string or sequence of artist names into a deduplicated list."""
    if isinstance(value, str):
        items = [value]
    elif isinstance(value, (list, tuple)):
        items = list(value)
    else:
        return []

    cleaned: list[str] = []
    seen: set[str] = set()
    for item in items:
        name = clean_artist_name(item)
        if not name:
            continue
        key = name.casefold()
        if key not in seen:
            seen.add(key)
            cleaned.append(name)
    return cleaned


def is_noise_artist(artist: str) -> bool:
    """Return True if an artist string looks like an upload/lyric channel rather than a performer."""
    if not artist:
        return True
    return bool(_NOISE_ARTIST_RE.search(artist))


def strip_noise_tags(title: str) -> str:
    """Strip common YouTube video/lyric/remaster suffixes without destroying real titles."""
    cleaned = clean_track_title(title)
    previous = None
    while cleaned != previous:
        previous = cleaned
        cleaned = _NOISE_BRACKET_RE.sub("", cleaned).strip()
        cleaned = _TRAILING_NOISE_RE.sub("", cleaned).strip()
    return " ".join(cleaned.split())


def extract_featured_artists(title: str) -> tuple[str, list[str]]:
    """Extract featured artists from '(feat. X)' or 'ft. X' and return (base_title, feat_artists)."""
    featured: list[str] = []
    working = title

    for match in _FEAT_BRACKET_RE.finditer(working):
        featured.extend(_split_artist_tokens(match.group(1)))
    working = _FEAT_BRACKET_RE.sub("", working).strip()

    inline = _FEAT_INLINE_RE.search(working)
    if inline:
        featured.extend(_split_artist_tokens(inline.group(1)))
        working = working[: inline.start()].strip()

    return " ".join(working.split()), clean_artist_list(featured)


def _split_artist_tokens(raw: str) -> list[str]:
    parts = re.split(r"\s*(?:,|&|\band\b|\bx\b)\s*", raw, flags=re.IGNORECASE)
    return [part.strip() for part in parts if part.strip()]


def _same_text(a: str, b: str) -> bool:
    na = unicodedata.normalize("NFKC", a).casefold().strip()
    nb = unicodedata.normalize("NFKC", b).casefold().strip()
    return bool(na and nb and (na == nb or na in nb or nb in na))


def parse_track_metadata(
    title: str,
    artists: list[str] | None = None,
) -> tuple[str, list[str]]:
    """Resolve clean display (title, artists) from potentially noisy YouTube metadata."""
    cleaned_title = strip_noise_tags(title)
    cleaned_artists = clean_artist_list(artists or [])

    if " | " in cleaned_title:
        head, tail = [part.strip() for part in cleaned_title.split(" | ", 1)]
        if head and tail and not is_noise_artist(tail):
            cleaned_title = head
            if not cleaned_artists or all(is_noise_artist(a) for a in cleaned_artists):
                cleaned_artists = clean_artist_list(_split_artist_tokens(tail))

    parts = _DASH_SPLIT_RE.split(cleaned_title, maxsplit=1)
    if len(parts) == 2:
        left, right = parts[0].strip(), parts[1].strip()
        if left and right:
            left_matches_artist = any(
                _same_text(left, artist) for artist in cleaned_artists
            )
            only_noise_artists = not cleaned_artists or all(
                is_noise_artist(artist) for artist in cleaned_artists
            )
            if left_matches_artist or only_noise_artists:
                base_right, feat = extract_featured_artists(right)
                resolved_artists = clean_artist_list(
                    _split_artist_tokens(left) + feat
                )
                return base_right or right, resolved_artists

    base_title, feat = extract_featured_artists(cleaned_title)
    if feat:
        return base_title or cleaned_title, clean_artist_list(cleaned_artists + feat)
    return cleaned_title or clean_track_title(title), cleaned_artists


def build_search_candidates(
    title: str,
    artists: list[str] | None = None,
) -> list[tuple[str, list[str]]]:
    """Build ordered, deduplicated (title, artists) search pairs for LRCLIB lookup."""
    raw_clean = clean_track_title(title)
    stripped = strip_noise_tags(raw_clean)
    parsed_title, parsed_artists = parse_track_metadata(raw_clean, artists)
    raw_artists = clean_artist_list(artists or [])

    candidates: list[tuple[str, list[str]]] = []

    def add(cand_title: str, cand_artists: list[str]) -> None:
        t = " ".join(str(cand_title or "").split())
        if not t:
            return
        a = clean_artist_list(cand_artists)
        pair = (t, a)
        if pair not in candidates:
            candidates.append(pair)

    add(parsed_title, parsed_artists)

    if stripped and stripped != parsed_title:
        add(stripped, parsed_artists or raw_artists)

    # Handle 'Song - Movie/Subtitle' when raw_artists is already a real artist.
    parts = _DASH_SPLIT_RE.split(stripped or raw_clean, maxsplit=1)
    if len(parts) == 2:
        left, right = parts[0].strip(), parts[1].strip()
        base_left, feat_left = extract_featured_artists(left)
        base_right, feat_right = extract_featured_artists(right)
        if raw_artists and not all(is_noise_artist(a) for a in raw_artists):
            add(base_left or left, clean_artist_list(raw_artists + feat_left))
        add(base_right or right, clean_artist_list(_split_artist_tokens(left) + feat_right))

    # Strip remaining parenthetical qualifiers like '(From "Movie")' if still present.
    no_parens = " ".join(re.sub(r"\([^)]*\)|\[[^]]*\]", " ", parsed_title).split())
    if no_parens and no_parens != parsed_title:
        add(no_parens, parsed_artists)

    # Artist-less fallback in case uploader/channel name disagrees with LRCLIB artist.
    if parsed_artists:
        add(parsed_title, [])
        if no_parens and no_parens != parsed_title:
            add(no_parens, [])

    return candidates
