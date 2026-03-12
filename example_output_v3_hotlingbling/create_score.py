import json
import re

ANALYSIS_PATH = "analysis.abc"
SCORE_PATH = "score.json"

# ---------------------------------------------------------------------------
# ABC parsing helpers
# ---------------------------------------------------------------------------

_NOTE_TO_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_KEY_TO_FIFTHS = {
    "Cb": -7, "Gb": -6, "Db": -5, "Ab": -4, "Eb": -3, "Bb": -2, "F": -1,
    "C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5, "F#": 6, "C#": 7,
}
_UNITS_PER_BEAT = 4  # L:1/16 → 1 unit = 0.25 quarter-note beats


def abc_pitch_to_midi(token):
    """Convert an ABC pitch token (e.g. 'C', '^c', 'D,') to a MIDI note number."""
    token = token.strip()
    if not token or token[0] == "z":
        return 0
    i, shift = 0, 0
    while i < len(token) and token[i] in "^_=":
        shift += 1 if token[i] == "^" else (-1 if token[i] == "_" else 0)
        i += 1
    if i >= len(token) or token[i].upper() not in _NOTE_TO_PC:
        return 0
    letter = token[i]
    is_lower = letter.islower()
    i += 1
    apos   = token.count("'")
    commas = token.count(",")
    octave = (5 if is_lower else 4) + apos - commas
    return max(0, min(127, (octave + 1) * 12 + (_NOTE_TO_PC[letter.upper()] + shift) % 12))


def abc_dur_to_beats(s):
    """Parse an ABC duration suffix and return duration in quarter-note beats."""
    if not s:
        return 1.0 / _UNITS_PER_BEAT
    if "/" in s:
        parts = s.split("/")
        num = int(parts[0]) if parts[0] else 1
        den = int(parts[1]) if parts[1] else 2
        return (num / den) / _UNITS_PER_BEAT
    return int(s) / _UNITS_PER_BEAT


def from_abc(abc_text):
    """Parse ABC notation and return a score dict (score.json schema)."""
    headers, body_lines, past_key = {}, [], False
    for line in abc_text.splitlines():
        line = line.strip()
        if not line or line.startswith("%"):
            continue
        m = re.match(r"^([A-Za-z]):\s*(.*)", line)
        if m:
            headers[m.group(1)] = m.group(2).strip()
            if m.group(1) == "K":
                past_key = True
        elif past_key:
            body_lines.append(line)

    # Parse headers
    q = headers.get("Q", "1/4=120")
    qm = re.search(r"=\s*(\d+)", q)
    tempo = int(qm.group(1)) if qm else 120

    mm = re.match(r"(\d+)/(\d+)", headers.get("M", "4/4"))
    beats, beat_type = (int(mm.group(1)), int(mm.group(2))) if mm else (4, 4)

    ks = headers.get("K", "C")
    mode   = "minor" if ks.endswith("m") else "major"
    fifths = _KEY_TO_FIFTHS.get(ks[:-1] if ks.endswith("m") else ks, 0)
    title  = headers.get("T", "Uploaded Song")

    # Tokenise body (remove bar lines)
    body = re.sub(r"\|+", " ", " ".join(body_lines))

    melody, beat = [], 0.0
    NOTE_RE = re.compile(r"([_^=]*)([A-Ga-g])([,']*)(\d*(?:/\d*)?)")
    REST_RE = re.compile(r"z(\d*(?:/\d*)?)")
    i = 0
    while i < len(body):
        if body[i].isspace():
            i += 1
            continue
        rm = REST_RE.match(body, i)
        if rm:
            beat += abc_dur_to_beats(rm.group(1))
            i = rm.end()
            continue
        nm = NOTE_RE.match(body, i)
        if nm:
            midi = abc_pitch_to_midi(nm.group(1) + nm.group(2) + nm.group(3))
            dur  = abc_dur_to_beats(nm.group(4))
            if midi > 0 and dur > 0:
                melody.append({
                    "start_beat":     round(beat, 6),
                    "duration_beats": round(dur, 6),
                    "midi_note":      midi,
                    "velocity":       80,
                })
            beat += dur
            i = nm.end()
            continue
        i += 1

    return {
        "version":        "0.1",
        "title":          title,
        "tempo_bpm":      tempo,
        "time_signature": {"beats": beats, "beat_type": beat_type},
        "ticks_per_beat": 480,
        "quantization":   {"grid": "1/16", "swing": 0.0},
        "key_signature":  {"fifths": fifths, "mode": mode},
        "melody":         melody,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    with open(ANALYSIS_PATH, "r") as f:
        abc_text = f.read()

    score = from_abc(abc_text)

    with open(SCORE_PATH, "w") as f:
        json.dump(score, f, indent=2)

    print(f"Wrote {SCORE_PATH} with {len(score['melody'])} notes")


if __name__ == "__main__":
    main()
