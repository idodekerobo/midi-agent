"""
ABC notation utilities for the music transcription pipeline.

Pipeline: analysis.json -> score.abc -> output.mid

ABC notation reference used here:
  - L:1/16 unit note length (all durations as multiples of 1/16 note)
  - Octave 4 (MIDI 60-71): uppercase letters, no modifier  (C D E F G A B)
  - Octave 5 (MIDI 72-83): lowercase letters, no modifier  (c d e f g a b)
  - Octave 3 (MIDI 48-59): uppercase + one comma           (C, D, ...)
  - Octave 6 (MIDI 84-95): lowercase + one apostrophe      (c' d' ...)
  - Sharps: ^C, Flats: _D
  - Rests: z (same duration rules as notes)
"""

import re
import mido

# Pitch class -> ABC name mapping (sharps preferred)
_PC_TO_ABC = ['C', '^C', 'D', '^D', 'E', 'F', '^F', 'G', '^G', 'A', '^A', 'B']

# Base semitone for each letter (case-insensitive)
_LETTER_TO_PC = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}


def midi_note_to_abc(midi_note: int) -> str:
    """Convert a MIDI note number to an ABC pitch string (no duration).

    Examples:
        60 -> 'C'   (C4)
        72 -> 'c'   (C5)
        48 -> 'C,'  (C3)
        61 -> '^C'  (C#4)
    """
    pitch_class = midi_note % 12
    octave = midi_note // 12 - 1  # C4=octave 4, C5=octave 5, etc.

    name = _PC_TO_ABC[pitch_class]  # e.g. 'C', '^C', 'D', ...

    def _lower(n: str) -> str:
        if n.startswith('^'):
            return '^' + n[1:].lower()
        if n.startswith('_'):
            return '_' + n[1:].lower()
        return n.lower()

    if octave == 4:
        return name
    if octave == 5:
        return _lower(name)
    if octave > 5:
        return _lower(name) + "'" * (octave - 5)
    if octave == 3:
        return name + ","
    # octave <= 2
    return name + "," * (4 - octave)


def abc_to_midi_note(abc_pitch: str) -> int:
    """Convert an ABC pitch string (no duration suffix) to a MIDI note number.

    Examples:
        'C'   -> 60
        'c'   -> 72
        'C,'  -> 48
        '^C'  -> 61
    """
    i = 0
    accidental = 0
    if i < len(abc_pitch) and abc_pitch[i] == '^':
        accidental = 1
        i += 1
    elif i < len(abc_pitch) and abc_pitch[i] == '_':
        accidental = -1
        i += 1

    if i >= len(abc_pitch):
        raise ValueError(f"Invalid ABC pitch: {abc_pitch!r}")

    letter = abc_pitch[i]
    i += 1
    if letter.upper() not in _LETTER_TO_PC:
        raise ValueError(f"Invalid note letter {letter!r} in {abc_pitch!r}")

    base = _LETTER_TO_PC[letter.upper()]
    octave = 4 if letter.isupper() else 5

    while i < len(abc_pitch) and abc_pitch[i] == ',':
        octave -= 1
        i += 1
    while i < len(abc_pitch) and abc_pitch[i] == "'":
        octave += 1
        i += 1

    return (octave + 1) * 12 + base + accidental


def duration_to_abc(duration_beats: float, L_denom: int = 16) -> str:
    """Convert a duration in quarter-note beats to an ABC duration multiplier string.

    With L:1/16, one unit = 1/16 note = 0.25 beats.
    Returns '' for 1 unit (no multiplier needed), otherwise the integer count.

    Examples (L_denom=16):
        0.25 beats -> ''      (1 unit  = 1/16 note)
        0.5  beats -> '2'     (2 units = 1/8  note)
        1.0  beats -> '4'     (4 units = 1/4  note)
        2.0  beats -> '8'     (8 units = 1/2  note)
        0.75 beats -> '3'     (3 units = dotted 1/8)
    """
    units_per_beat = L_denom / 4.0  # 4.0 for L:1/16
    units = max(1, round(duration_beats * units_per_beat))
    return "" if units == 1 else str(units)


def abc_duration_to_beats(multiplier: str, L_denom: int = 16) -> float:
    """Convert an ABC duration multiplier string back to quarter-note beats.

    Examples (L_denom=16):
        ''  -> 0.25
        '2' -> 0.5
        '4' -> 1.0
        '3' -> 0.75
    """
    units_per_beat = L_denom / 4.0
    if not multiplier or multiplier == "1":
        units = 1.0
    elif "/" in multiplier:
        parts = multiplier.split("/")
        num = float(parts[0]) if parts[0] else 1.0
        den = float(parts[1]) if parts[1] else 2.0
        units = num / den
    else:
        units = float(multiplier)
    return units / units_per_beat


def score_to_abc(score: dict) -> str:
    """Convert a score dict (score.json schema) to an ABC notation string.

    The output uses L:1/16 as the unit note length and fills gaps between
    notes with rest tokens ('z'). Output is strictly monophonic.
    """
    tempo = float(score.get("tempo_bpm", 120))
    title = str(score.get("title", "Transcription"))
    ts = score.get("time_signature", {"beats": 4, "beat_type": 4})
    melody = score.get("melody", [])

    header = "\n".join([
        "X:1",
        f"T:{title}",
        f"M:{ts['beats']}/{ts['beat_type']}",
        "L:1/16",
        f"Q:1/4={int(round(tempo))}",
        "K:C",
    ])

    notes = sorted(melody, key=lambda n: float(n["start_beat"]))
    tokens: list[str] = []
    cursor = 0.0

    for note in notes:
        start = float(note["start_beat"])
        dur = float(note["duration_beats"])
        midi = int(note["midi_note"])

        # Fill gap with rest
        if start > cursor + 1e-6:
            rest_mult = duration_to_abc(start - cursor)
            tokens.append("z" + rest_mult)

        pitch = midi_note_to_abc(midi)
        dur_mult = duration_to_abc(dur)
        tokens.append(pitch + dur_mult)
        cursor = start + dur

    body = " ".join(tokens)
    return header + "\n" + body


def abc_to_midi(abc_text: str, out_path: str, ticks_per_beat: int = 480) -> None:
    """Parse ABC notation text and write a type-0 MIDI file.

    Supports the subset of ABC produced by score_to_abc:
      - L:1/16 unit length
      - Q:1/4=<bpm> tempo
      - Notes with integer multipliers (no ties, no chords, no repeats)
      - Rests (z)
    """
    tempo_bpm = 120
    L_denom = 16

    body_lines: list[str] = []
    for line in abc_text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        # Header field: single letter + colon
        if len(stripped) >= 2 and stripped[1] == ':' and stripped[0].isalpha():
            if stripped.startswith("Q:"):
                q_val = stripped[2:].strip()
                try:
                    tempo_bpm = int(q_val.split("=")[-1])
                except ValueError:
                    pass
            elif stripped.startswith("L:"):
                l_val = stripped[2:].strip()
                if "/" in l_val:
                    try:
                        L_denom = int(l_val.split("/")[1])
                    except ValueError:
                        pass
        else:
            body_lines.append(stripped)

    body = " ".join(body_lines)

    # Tokenise: optional accidental, note/rest letter, octave modifiers, duration
    token_re = re.compile(r'([_^]?)([A-Ga-gz])([,\']*)((?:\d+(?:/\d*)?|/\d*)?)')

    units_per_beat = L_denom / 4.0
    ticks_per_unit = ticks_per_beat / units_per_beat  # e.g. 120 for tpb=480, L:1/16

    # Collect absolute-tick events then convert to delta
    events: list[tuple[int, str, int, int]] = []  # (abs_tick, on|off, note, vel)
    current_tick = 0

    for acc, letter, oct_mods, dur_str in token_re.findall(body):
        if not dur_str or dur_str == "1":
            units = 1.0
        elif "/" in dur_str:
            parts = dur_str.split("/")
            num = float(parts[0]) if parts[0] else 1.0
            den = float(parts[1]) if parts[1] else 2.0
            units = num / den
        else:
            units = float(dur_str)

        ticks = max(1, round(units * ticks_per_unit))

        if letter.lower() == 'z':
            current_tick += ticks
            continue

        base = _LETTER_TO_PC[letter.upper()]
        octave = 4 if letter.isupper() else 5
        for m in oct_mods:
            if m == ',':
                octave -= 1
            elif m == "'":
                octave += 1

        semitone_offset = 1 if acc == '^' else (-1 if acc == '_' else 0)
        midi_note = max(0, min(127, (octave + 1) * 12 + base + semitone_offset))

        events.append((current_tick, 'on', midi_note, 64))
        events.append((current_tick + ticks, 'off', midi_note, 0))
        current_tick += ticks

    # note_off before note_on at the same tick for clean voice leading
    events.sort(key=lambda e: (e[0], 0 if e[1] == 'off' else 1))

    mid = mido.MidiFile(ticks_per_beat=ticks_per_beat, type=0)
    track = mido.MidiTrack()
    mid.tracks.append(track)

    track.append(mido.MetaMessage('set_tempo', tempo=mido.bpm2tempo(tempo_bpm), time=0))
    track.append(mido.Message('program_change', program=0, channel=0, time=0))

    prev_tick = 0
    for abs_tick, evt_type, note, vel in events:
        delta = abs_tick - prev_tick
        if evt_type == 'on':
            track.append(mido.Message('note_on', note=note, velocity=vel, channel=0, time=delta))
        else:
            track.append(mido.Message('note_off', note=note, velocity=0, channel=0, time=delta))
        prev_tick = abs_tick

    mid.save(out_path)
