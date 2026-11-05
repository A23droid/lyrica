
import re
from bisect import bisect_right


TIMESTAMP_PATTERN = re.compile(
    r"\[(\d{1,2}):(\d{2})(?:\.(\d{1,3}))?\]"
)


def parse_timestamp(timestamp):
    minutes, seconds = timestamp.split(":")
    return int(minutes) * 60 + float(seconds)


def parse_synced_lyrics(lyrics):
    lines = []

    for line in lyrics.splitlines():
        timestamps = TIMESTAMP_PATTERN.findall(line)

        if not timestamps:
            continue

        text = TIMESTAMP_PATTERN.sub("", line).strip()

        for minutes, seconds, fraction in timestamps:
            fraction = (fraction or "0").ljust(3, "0")
            timestamp = int(minutes) * 60 + int(seconds) + int(fraction) / 1000

            lines.append({
                "time": timestamp,
                "text": text
            })

    return sorted(lines, key=lambda item: item["time"])


def get_current_index(lines, position_seconds):
    if not lines:
        return -1

    timestamps = [line["time"] for line in lines]
    return bisect_right(timestamps, position_seconds) - 1


def get_current_lyric(lines, position_seconds):
    index = get_current_index(lines, position_seconds)

    if index < 0:
        return None

    return lines[index]["text"]


def get_lyric_context(lines, position_seconds):
    """Return the previous, current and next timed lyric lines."""
    index = get_current_index(lines, position_seconds)

    if index < 0:
        return {
            "previous_lyric": None,
            "current_lyric": None,
            "next_lyric": lines[0]["text"] if lines else None,
        }

    return {
        "previous_lyric": lines[index - 1]["text"] if index > 0 else None,
        "current_lyric": lines[index]["text"],
        "next_lyric": (
            lines[index + 1]["text"]
            if index + 1 < len(lines)
            else None
        ),
    }


if __name__ == "__main__":
    sample = """
[01:04.05] Come in here, dear boy, have a cigar
[01:08.04] You're gonna go far, you're gonna fly high
[01:14.70] You're never gonna die, you're gonna make it if you try
"""

    parsed = parse_synced_lyrics(sample)

    for position in [64.05, 66.0, 68.04, 75.0]:
        print(f"{position}s -> {get_current_lyric(parsed, position)}")

"""
pkill -TERM -x zen

while pgrep -x zen >/dev/null
    sleep 1
end

~/.tarball-installations/zen/zen --remote-debugging-port=9222

curl http://127.0.0.1:9222/json
"""