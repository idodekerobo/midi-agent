"""ABC notation serialization utilities for the midi-agent pipeline.

Provides:
  to_abc(score)   – Convert a score dict (score.json schema) to an ABC string.
  from_abc(text)  – Parse an ABC notation string back to a score dict.
"""

import re

# ---------------------------------------------------------------------------
# Internal constants
# ---------------------------------------------------------------------------

# Maps pitch class (0-11) → (base_letter, accidental_prefix) using sharps.
_PITCH_CLASS_TO_ABC: dict[int, tuple[str, str]] = {
    0:  ("C", ""),
    1:  ("C", "^"),
    2:  ("D", ""),
    3:  ("D", "^"),
    4:  ("E", ""),
    5:  ("F", ""),
    6:  ("F", "^"),
    7:  ("G", ""),
    8:  ("G", "^"),
    9:  ("A", ""),
    10: ("A", "^"),
    11: ("B", ""),
}

# Maps key-signature fifths count ↔ ABC key name (major).
_FIFTHS_TO_KEY: dict[int, str] = {
    -7: "Cb", -6: "Gb", -5: "Db", -4: "Ab", -3: "Eb", -2: "Bb", -1: "F",
     0: "C",   1: "G",  2: "D",  3: "A",  4: "E",  5: "B",  6: "F#", 7: "C#",
}
_KEY_TO_FIFTHS: dict[str, int] = {v: k for k, v in _FIFTHS_TO_KEY.items()}

# Default note length: L:1/16.  One quarter-note beat = 4 sixteenth notes.
_UNITS_PER_BEAT = 4


# ---------------------------------------------------------------------------
# MIDI ↔ ABC pitch helpers
# ---------------------------------------------------------------------------

def midi_to_abc_pitch(midi_note: int) -> str:
    """Convert a MIDI note number to an ABC pitch token.

    Octave convention (matches most ABC tools / MuseScore):
      • Uppercase C..B  → MIDI 60..71  (C4..B4)
      • Lowercase c..b  → MIDI 72..83  (C5..B5)
      • Apostrophe(s)   → raise above lowercase: c' = C6 (MIDI 84)
      • Uppercase + ,   → MIDI 48..59  (C3..B3)
      • Additional ,    → lower by octave below C,
    """
    pc = midi_note % 12
    octave = midi_note // 12 - 1  # MIDI 60 → octave 4
    letter, accidental = _PITCH_CLASS_TO_ABC[pc]

    if octave >= 5:
        note_letter = letter.lower() + "'" * (octave - 5)
    elif octave == 4:
        note_letter = letter  # uppercase, no modifier
    elif octave == 3:
        note_letter = letter + ","
    else:
        note_letter = letter + "," * (4 - octave)

    return accidental + note_letter


def abc_pitch_to_midi(token: str) -> int:
    """Convert a single ABC pitch token (no duration suffix) to a MIDI note.

    Returns 0 for rests (``z``) or unrecognised tokens.
    """
    token = token.strip()
    if not token or token[0] == "z":
        return 0

    _NOTE_TO_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

    i = 0
    semitone_shift = 0
    while i < len(token) and token[i] in "^_=":
        if token[i] == "^":
            semitone_shift += 1
        elif token[i] == "_":
            semitone_shift -= 1
        i += 1

    if i >= len(token):
        return 0

    letter = token[i]
    if letter.upper() not in _NOTE_TO_PC:
        return 0

    pc = _NOTE_TO_PC[letter.upper()] + semitone_shift
    is_lower = letter.islower()
    i += 1

    apostrophes = 0
    commas = 0
    while i < len(token):
        if token[i] == "'":
            apostrophes += 1
        elif token[i] == ",":
            commas += 1
        i += 1

    # Base octave: uppercase → 4, lowercase → 5
    base_octave = 5 if is_lower else 4
    octave = base_octave + apostrophes - commas

    midi = (octave + 1) * 12 + (pc % 12)
    return max(0, min(127, midi))


# ---------------------------------------------------------------------------
# Duration helpers  (L:1/16 assumed throughout)
# ---------------------------------------------------------------------------

def _beats_to_abc_duration(duration_beats: float) -> str:
    """Return the ABC duration suffix for *duration_beats* quarter-note beats.

    Assumes default note length L:1/16 (1 unit = 0.25 quarter beats).
    """
    units = round(duration_beats * _UNITS_PER_BEAT)
    units = max(1, units)
    return "" if units == 1 else str(units)


def _abc_duration_to_beats(duration_str: str) -> float:
    """Parse an ABC duration suffix (e.g. '', '2', '4', '/2', '3/2') and
    return duration in quarter-note beats (assuming L:1/16).
    """
    if not duration_str:
        units: float = 1.0
    elif "/" in duration_str:
        parts = duration_str.split("/")
        num = int(parts[0]) if parts[0] else 1
        den = int(parts[1]) if parts[1] else 2
        units = num / den
    else:
        units = float(duration_str)
    return units / _UNITS_PER_BEAT


# ---------------------------------------------------------------------------
# ABC serialisation: score dict → ABC string
# ---------------------------------------------------------------------------

def to_abc(score: dict) -> str:
    """Serialise a *score* dict (midi-agent score.json schema) to ABC notation.

    Required headers produced: X:, T:, M:, L:, Q:, K:
    Melody is monophonic; gaps between notes are filled with rests.
    """
    tempo_bpm = float(score.get("tempo_bpm", 120))
    ts        = score.get("time_signature", {})
    beats     = int(ts.get("beats", 4))
    beat_type = int(ts.get("beat_type", 4))
    ks        = score.get("key_signature", {})
    fifths    = int(ks.get("fifths", 0))
    mode      = ks.get("mode", "major")
    title     = score.get("title", "Transcription")
    melody    = sorted(score.get("melody", []), key=lambda n: n["start_beat"])

    key = _FIFTHS_TO_KEY.get(fifths, "C")
    if mode == "minor":
        key += "m"

    header_lines = [
        "X:1",
        f"T:{title}",
        f"M:{beats}/{beat_type}",
        "L:1/16",
        f"Q:1/4={int(tempo_bpm)}",
        f"K:{key}",
    ]

    # Build a flat list of (pitch_token, duration_beats) events from the melody,
    # inserting rests for any gaps.
    raw_events: list[tuple[str, float]] = []
    cursor = 0.0

    for note in melody:
        start = float(note["start_beat"])
        dur   = float(note["duration_beats"])
        midi  = int(note["midi_note"])

        if start > cursor + 0.001:
            raw_events.append(("z", start - cursor))

        pitch = midi_to_abc_pitch(midi) if midi > 0 else "z"
        raw_events.append((pitch, dur))
        cursor = start + dur

    # Split events at measure boundaries so no token spans a bar line.
    measure_len = float(beats)
    flat: list[tuple[str, float]] = []
    pos = 0.0
    for pitch, dur in raw_events:
        remaining = dur
        while remaining > 0.001:
            measure_idx = int(pos / measure_len)
            measure_end = (measure_idx + 1) * measure_len
            available   = measure_end - pos
            chunk       = min(remaining, available)
            flat.append((pitch, chunk))
            pos       += chunk
            remaining -= chunk

    # Group into measures.
    measures: list[list[tuple[str, float]]] = []
    current_measure: list[tuple[str, float]] = []
    measure_total = 0.0

    for pitch, dur in flat:
        current_measure.append((pitch, dur))
        measure_total += dur
        if abs(measure_total - measure_len) < 0.001:
            measures.append(current_measure)
            current_measure = []
            measure_total = 0.0

    if current_measure:
        # Fill last partial measure with a rest.
        if measure_total < measure_len - 0.001:
            current_measure.append(("z", measure_len - measure_total))
        measures.append(current_measure)

    # Render each measure to a string of ABC tokens.
    def render_measure(m: list[tuple[str, float]]) -> str:
        tokens = []
        for pitch, dur in m:
            suffix = _beats_to_abc_duration(dur)
            tokens.append(f"{pitch}{suffix}" if pitch != "z" else f"z{suffix}")
        return " ".join(tokens)

    # 4 measures per line for readability.
    body_lines = []
    for i in range(0, len(measures), 4):
        chunk = [render_measure(m) for m in measures[i : i + 4]]
        body_lines.append(" | ".join(chunk) + " |")

    return "\n".join(header_lines) + "\n" + "\n".join(body_lines) + "\n"


# ---------------------------------------------------------------------------
# ABC deserialisation: ABC string → score dict
# ---------------------------------------------------------------------------

_NOTE_RE = re.compile(r"([_^=]*)([A-Ga-g])([,']*)(\d*(?:/\d*)?)")
_REST_RE = re.compile(r"z(\d*(?:/\d*)?)")


def from_abc(abc_text: str) -> dict:
    """Parse an ABC notation string (as produced by *to_abc*) and return a
    score dict compatible with the midi-agent score.json schema.

    Velocity defaults to 80 (ABC notation carries no velocity information).
    """
    headers: dict[str, str] = {}
    body_lines: list[str] = []
    past_key = False

    for raw_line in abc_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("%"):
            continue
        m = re.match(r"^([A-Za-z]):\s*(.*)", line)
        if m:
            headers[m.group(1)] = m.group(2).strip()
            if m.group(1) == "K":
                past_key = True
        elif past_key:
            body_lines.append(line)

    # Parse tempo from Q: header (e.g. "1/4=120" or "120").
    tempo_bpm = 120
    q_header = headers.get("Q", "1/4=120")
    q_match = re.search(r"=\s*(\d+)", q_header)
    if q_match:
        tempo_bpm = int(q_match.group(1))
    elif re.match(r"^\d+$", q_header.strip()):
        tempo_bpm = int(q_header.strip())

    beats, beat_type = 4, 4
    m_header = headers.get("M", "4/4")
    mm = re.match(r"(\d+)/(\d+)", m_header)
    if mm:
        beats, beat_type = int(mm.group(1)), int(mm.group(2))

    key_str  = headers.get("K", "C")
    mode     = "minor" if key_str.endswith("m") else "major"
    key_root = key_str[:-1] if key_str.endswith("m") else key_str
    fifths   = _KEY_TO_FIFTHS.get(key_root, 0)
    title    = headers.get("T", "Transcription")

    # Tokenise body (remove bar lines first).
    body = " ".join(body_lines)
    body = re.sub(r"\|+", " ", body)

    melody: list[dict] = []
    current_beat = 0.0
    i = 0

    while i < len(body):
        if body[i].isspace():
            i += 1
            continue

        rm = _REST_RE.match(body, i)
        if rm:
            dur = _abc_duration_to_beats(rm.group(1))
            current_beat += dur
            i = rm.end()
            continue

        nm = _NOTE_RE.match(body, i)
        if nm:
            accidental = nm.group(1)
            letter     = nm.group(2)
            octave_mod = nm.group(3)
            dur_str    = nm.group(4)
            pitch_token = accidental + letter + octave_mod
            midi = abc_pitch_to_midi(pitch_token)
            dur  = _abc_duration_to_beats(dur_str)

            if midi > 0 and dur > 0:
                melody.append({
                    "start_beat":     round(current_beat, 6),
                    "duration_beats": round(dur, 6),
                    "midi_note":      midi,
                    "velocity":       80,
                })
            current_beat += dur
            i = nm.end()
            continue

        i += 1  # skip unrecognised character

    return {
        "version":        "0.1",
        "title":          title,
        "tempo_bpm":      tempo_bpm,
        "time_signature": {"beats": beats, "beat_type": beat_type},
        "ticks_per_beat": 480,
        "quantization":   {"grid": "1/16", "swing": 0.0},
        "key_signature":  {"fifths": fifths, "mode": mode},
        "melody":         melody,
    }
