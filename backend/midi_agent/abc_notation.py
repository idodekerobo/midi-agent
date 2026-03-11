"""
ABC notation utilities for monophonic MIDI transcription.

Canonical intermediate representation pipeline:
    analysis.json -> score.abc -> output.mid

ABC subset supported:
  - Header fields: X, T, M, L, Q, K
  - Single voice note stream (no chords, no multi-voice)
  - Note lengths as integer multiples of L:1/16
  - Rests (z), barlines (|)
  - Accidentals: ^ (sharp), = (natural)
  - Octave modifiers: ' (up), , (down)
"""

from __future__ import annotations

import math
import re
from typing import Optional

from mido import MidiFile, MidiTrack, Message, MetaMessage, bpm2tempo


# ---------------------------------------------------------------------------
# Pitch mappings
# ---------------------------------------------------------------------------

# Pitch class index (0=C, 1=C#, ..., 11=B) to ABC note name.
# Sharps only (no flats).
_PC_TO_ABC_UPPER = ["C", "^C", "D", "^D", "E", "F", "^F", "G", "^G", "A", "^A", "B"]
_PC_TO_ABC_LOWER = ["c", "^c", "d", "^d", "e", "f", "^f", "g", "^g", "a", "^a", "b"]

# Reverse mapping: natural note name -> pitch class
_NOTE_NAME_PC: dict[str, int] = {
    "C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11,
    "c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11,
}


def midi_note_to_abc(midi: int) -> str:
    """Convert a MIDI note number to an ABC pitch token (sharps only, no length).

    Uses the standard ABC octave convention:
      - octave 3 (MIDI 48-59): uppercase, no modifier  e.g. C D E
      - octave 4 (MIDI 60-71): lowercase, no modifier  e.g. c d e
      - octave 5 (MIDI 72-83): lowercase + '           e.g. c' d'
      - octave 2 (MIDI 36-47): uppercase + ,           e.g. C, D,
      etc.

    Examples:
        >>> midi_note_to_abc(60)   # C4 / middle C
        'c'
        >>> midi_note_to_abc(69)   # A4
        'a'
        >>> midi_note_to_abc(72)   # C5
        "c'"
        >>> midi_note_to_abc(48)   # C3
        'C'
        >>> midi_note_to_abc(61)   # C#4
        '^c'
    """
    pitch_class = midi % 12
    # Scientific octave: MIDI 60 = C4 → octave 4
    octave = midi // 12 - 1

    if octave >= 4:
        name = _PC_TO_ABC_LOWER[pitch_class]
        modifier = "'" * (octave - 4)
    elif octave == 3:
        name = _PC_TO_ABC_UPPER[pitch_class]
        modifier = ""
    else:
        name = _PC_TO_ABC_UPPER[pitch_class]
        modifier = "," * (3 - octave)

    return name + modifier


def abc_to_midi_note(token: str) -> int:
    """Convert an ABC pitch token (no length suffix) to a MIDI note number.

    Handles:
      - Optional leading accidental: ^ (sharp), = (natural, no-op here), _ (flat)
      - Note letter A-G / a-g
      - Octave modifiers: ' (up one octave each), , (down one octave each)

    Examples:
        >>> abc_to_midi_note('c')
        60
        >>> abc_to_midi_note("c'")
        72
        >>> abc_to_midi_note('^c')
        61
        >>> abc_to_midi_note('C')
        48
        >>> abc_to_midi_note('C,')
        36
    """
    token = token.strip()

    # Parse accidental prefix
    accidental = 0
    idx = 0
    while idx < len(token) and token[idx] in "^_=":
        if token[idx] == "^":
            accidental += 1
        elif token[idx] == "_":
            accidental -= 1
        # '=' is natural — no change
        idx += 1

    if idx >= len(token):
        raise ValueError(f"No note letter found in token: {token!r}")

    letter = token[idx]
    if letter not in _NOTE_NAME_PC:
        raise ValueError(f"Unknown note letter {letter!r} in token: {token!r}")

    pitch_class = (_NOTE_NAME_PC[letter] + accidental) % 12
    idx += 1

    # Octave from letter case
    is_lower = letter.islower()
    base_octave = 4 if is_lower else 3

    # Octave modifiers
    octave_offset = 0
    while idx < len(token):
        if token[idx] == "'":
            octave_offset += 1
        elif token[idx] == ",":
            octave_offset -= 1
        else:
            break
        idx += 1

    octave = base_octave + octave_offset
    return (octave + 1) * 12 + pitch_class


# ---------------------------------------------------------------------------
# Length encoding
# ---------------------------------------------------------------------------

def beats_to_abc_len(beats: float, default_unit_beats: float = 0.25) -> str:
    """Return the ABC length multiplier string for a duration in beats.

    With L:1/16, the default unit is 1/16 of a quarter note = 0.25 beats.
    The returned string is the integer multiplier (empty string when 1).

    Examples (default_unit_beats=0.25):
        0.25 beats → ''     (one 1/16 unit, multiplier omitted)
        0.5  beats → '2'
        1.0  beats → '4'    (quarter note)
        2.0  beats → '8'    (half note)
    """
    ratio = beats / default_unit_beats
    n = max(1, int(round(ratio)))
    return "" if n == 1 else str(n)


def abc_len_to_beats(length_str: str, default_unit_beats: float = 0.25) -> float:
    """Convert an ABC length multiplier string back to beats.

    Examples (default_unit_beats=0.25):
        ''  → 0.25
        '2' → 0.5
        '4' → 1.0
    """
    if not length_str:
        return default_unit_beats
    return int(length_str) * default_unit_beats


# ---------------------------------------------------------------------------
# Score → ABC
# ---------------------------------------------------------------------------

def score_to_abc(score: dict) -> str:
    """Convert a score dict (score.json format) to an ABC notation string.

    The score dict schema (subset used here):
        {
            "title": str,
            "tempo_bpm": float,
            "time_signature": {"beats": int, "beat_type": int},
            "melody": [
                {"start_beat": float, "duration_beats": float,
                 "midi_note": int, "velocity": int},
                ...
            ]
        }

    Output ABC uses:
        X:1  T:<title>  M:<n>/<d>  L:1/16  Q:1/4=<bpm>  K:C
    Body is a single-voice note stream with rests (z) filling gaps and
    barlines (|) at every measure boundary.
    """
    tempo_bpm = float(score.get("tempo_bpm", 120))
    time_sig = score.get("time_signature", {"beats": 4, "beat_type": 4})
    beats_per_measure = int(time_sig["beats"])
    title = score.get("title", "Transcription")

    melody = sorted(score.get("melody", []), key=lambda x: float(x["start_beat"]))

    DEFAULT_UNIT = 0.25  # 1/16 note in beat units (quarter = 4 units)

    # Determine total length — round up to a whole number of measures
    if melody:
        total_end = max(
            float(n["start_beat"]) + float(n["duration_beats"]) for n in melody
        )
    else:
        total_end = float(beats_per_measure)

    n_measures = max(1, math.ceil(total_end / beats_per_measure))
    total_beats = n_measures * beats_per_measure

    # Build ordered segment list: (start, dur, midi_note_or_None)
    segments: list[tuple[float, float, Optional[int]]] = []
    cur = 0.0

    for note in melody:
        s = float(note["start_beat"])
        d = float(note["duration_beats"])
        m = int(note["midi_note"])

        if s > cur + 1e-9:
            segments.append((cur, s - cur, None))  # rest

        if d > 1e-9 and m > 0:
            segments.append((s, d, m))
            cur = s + d
        else:
            cur = s

    if cur < total_beats - 1e-9:
        segments.append((cur, total_beats - cur, None))  # trailing rest

    # Split segments at measure boundaries so we can insert barlines correctly
    split_segs: list[tuple[float, float, Optional[int]]] = []
    for start, dur, midi in segments:
        remaining = dur
        pos = start
        while remaining > 1e-9:
            measure_idx = int(pos / beats_per_measure)
            measure_end = (measure_idx + 1) * beats_per_measure
            chunk = min(pos + remaining, measure_end) - pos
            if chunk > 1e-9:
                split_segs.append((pos, chunk, midi))
            pos += chunk
            remaining -= chunk

    # Emit ABC header
    m_num = time_sig["beats"]
    m_den = time_sig["beat_type"]
    lines = [
        "X:1",
        f"T:{title}",
        f"M:{m_num}/{m_den}",
        "L:1/16",
        f"Q:1/4={int(round(tempo_bpm))}",
        "K:C",
    ]

    # Build body tokens
    body_tokens: list[str] = []
    beat_in_measure = 0.0

    for start, dur, midi in split_segs:
        length_str = beats_to_abc_len(dur, DEFAULT_UNIT)
        if midi is not None:
            token = midi_note_to_abc(midi) + length_str
        else:
            token = "z" + (length_str if length_str else "1")

        body_tokens.append(token)
        beat_in_measure += dur

        if abs(beat_in_measure - beats_per_measure) < 1e-9:
            body_tokens.append("|")
            beat_in_measure = 0.0

    # Remove trailing barline
    while body_tokens and body_tokens[-1] == "|":
        body_tokens.pop()

    lines.append(" ".join(body_tokens))
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# ABC → event list
# ---------------------------------------------------------------------------

# Tokenizer regex for our ABC subset:
#   - Rest:  z followed by optional digits
#   - Note:  optional accidental(s), note letter, octave modifiers, optional digits
#   - Barline: |
_TOKEN_RE = re.compile(
    r"([_^=]*[A-Ga-g][,']*\d*)"   # note (pitch + optional length)
    r"|(z\d*)"                      # rest
    r"|(\|)"                        # barline
)


def parse_abc_to_events(abc_str: str) -> dict:
    """Parse our ABC notation subset into a structured event list.

    Returns a dict:
        {
            "tempo_bpm": float,
            "time_signature": {"beats": int, "beat_type": int},
            "default_unit_beats": float,   # 0.25 for L:1/16
            "events": [
                {"start_16th": int, "dur_16ths": int,
                 "midi_note": int, "type": "note"},
                {"start_16th": int, "dur_16ths": int, "type": "rest"},
                ...
            ]
        }

    start_16th / dur_16ths are in 1/16-note units.
    """
    lines = abc_str.splitlines()

    # Parse header fields
    header: dict[str, str] = {}
    body_lines: list[str] = []
    in_body = False

    for line in lines:
        line = line.strip()
        if not line or line.startswith("%"):
            continue
        m = re.match(r"^([A-Za-z]):(.*)", line)
        if m and not in_body:
            header[m.group(1)] = m.group(2).strip()
            if m.group(1) == "K":
                in_body = True  # body starts after K: line
        else:
            body_lines.append(line)

    # Tempo
    tempo_bpm = 120.0
    q_field = header.get("Q", "1/4=120")
    q_match = re.search(r"(\d+)\s*$", q_field)
    if q_match:
        tempo_bpm = float(q_match.group(1))

    # Time signature
    beats = 4
    beat_type = 4
    m_field = header.get("M", "4/4")
    m_match = re.match(r"(\d+)/(\d+)", m_field)
    if m_match:
        beats = int(m_match.group(1))
        beat_type = int(m_match.group(2))

    # Default unit length in beats
    # L:1/16 → 0.25 beats (relative to quarter note)
    default_unit_beats = 0.25
    l_field = header.get("L", "1/16")
    l_match = re.match(r"1/(\d+)", l_field)
    if l_match:
        denom = int(l_match.group(1))
        # beats per unit: (4 / denom) if beat_type is 4
        default_unit_beats = 4.0 / denom

    body = " ".join(body_lines)

    # Parse tokens
    events: list[dict] = []
    pos_16th = 0  # current position in 1/16 units

    for match in _TOKEN_RE.finditer(body):
        note_tok = match.group(1)
        rest_tok = match.group(2)
        # barline group (3) — no action needed

        if note_tok:
            # Split pitch from length digits
            len_match = re.search(r"\d+$", note_tok)
            if len_match:
                pitch_part = note_tok[: len_match.start()]
                length_str = len_match.group(0)
            else:
                pitch_part = note_tok
                length_str = ""

            dur_beats = abc_len_to_beats(length_str, default_unit_beats)
            dur_16ths = max(1, int(round(dur_beats / 0.25)))

            try:
                midi = abc_to_midi_note(pitch_part)
            except ValueError:
                midi = 0

            if midi > 0:
                events.append(
                    {
                        "type": "note",
                        "start_16th": pos_16th,
                        "dur_16ths": dur_16ths,
                        "midi_note": midi,
                    }
                )
            pos_16th += dur_16ths

        elif rest_tok:
            len_str = rest_tok[1:]  # strip leading 'z'
            if len_str:
                dur_16ths = int(len_str)
            else:
                dur_16ths = 1
            events.append(
                {
                    "type": "rest",
                    "start_16th": pos_16th,
                    "dur_16ths": dur_16ths,
                }
            )
            pos_16th += dur_16ths

    return {
        "tempo_bpm": tempo_bpm,
        "time_signature": {"beats": beats, "beat_type": beat_type},
        "default_unit_beats": default_unit_beats,
        "events": events,
    }


# ---------------------------------------------------------------------------
# ABC → MIDI
# ---------------------------------------------------------------------------

def abc_to_midi(abc_str: str, out_path: str, velocity: int = 80) -> None:
    """Render an ABC string to a MIDI file.

    Uses:
        - ticks_per_beat = 480
        - program 0 (Acoustic Grand Piano), channel 0
        - Deterministic delta-time ordering
    """
    parsed = parse_abc_to_events(abc_str)
    tempo_bpm = parsed["tempo_bpm"]
    ts = parsed["time_signature"]
    events = parsed["events"]

    TPQ = 480  # ticks per quarter note
    TICKS_PER_16TH = TPQ // 4  # 120 ticks

    mid = MidiFile(ticks_per_beat=TPQ)
    track = MidiTrack()
    mid.tracks.append(track)

    track.append(MetaMessage("set_tempo", tempo=bpm2tempo(tempo_bpm), time=0))
    track.append(
        MetaMessage(
            "time_signature",
            numerator=ts["beats"],
            denominator=ts["beat_type"],
            time=0,
        )
    )
    track.append(Message("program_change", program=0, channel=0, time=0))

    # Build absolute-tick event list (note_on / note_off only)
    abs_events: list[tuple[int, Message]] = []
    for ev in events:
        if ev["type"] != "note":
            continue
        start_tick = ev["start_16th"] * TICKS_PER_16TH
        end_tick = start_tick + max(1, ev["dur_16ths"] * TICKS_PER_16TH)
        vel = max(1, min(127, velocity))
        midi_note = ev["midi_note"]
        abs_events.append((start_tick, Message("note_on", note=midi_note, velocity=vel, channel=0)))
        abs_events.append((end_tick, Message("note_off", note=midi_note, velocity=0, channel=0)))

    # Sort by tick then by type (note_off before note_on at same tick)
    abs_events.sort(key=lambda x: (x[0], 0 if x[1].type == "note_off" else 1))

    last = 0
    for tick, msg in abs_events:
        msg.time = max(0, tick - last)
        track.append(msg)
        last = tick

    mid.save(out_path)
