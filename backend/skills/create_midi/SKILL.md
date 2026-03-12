# Create `analysis.abc` (melody) → MusicXML + MIDI (librosa + mido)

## Goal

From `uploaded_audio.mp3`, produce these files in the working directory:
- `analysis.abc` (transcribed monophonic melody in ABC notation)
- `score.json` (monophonic melody in beats – derived from `analysis.abc`)
- `score.musicxml` (deterministic notation rendering)
- `output.mid` (deterministic playback rendering)

## Constraints (must follow)
- Output **monophonic melody** only (no overlapping notes).
- `analysis.abc` must contain valid ABC headers: `X:`, `T:`, `M:`, `L:`, `Q:`, `K:`.
- `score.json` must be valid JSON (no prose/markdown).
- Use `ticks_per_beat = 480`.
- Use `time_signature = 4/4` unless there is strong evidence otherwise.
- Quantize to `1/16` grid (beats) and avoid tuplets.
- Do not allow a note to cross a measure boundary. If it would, split it.
- **Do NOT write `analysis.json`.** The analysis output is `analysis.abc`.

---

## Step 1: Write `analysis.abc` from audio (librosa → ABC notation)

Extract audio features with librosa, process into a monophonic melody, and
serialize as ABC notation.  The script must:
1. Load audio and extract: tempo, beat times, onset times, pitch (pyin → MIDI
   float), loudness (RMS).
2. Segment by onset boundaries, assign a stable MIDI pitch per segment (median
   of voiced pyin frames), map RMS to velocity.
3. Quantize to a 1/16 beat grid; remove very short segments (< 0.05 s).
4. Resolve overlaps so the melody is strictly monophonic.
5. Serialize the melody to ABC notation and write `analysis.abc`.

### ABC serialization helpers (embed in `analyze_audio.py`)

```python
# ---------------------------------------------------------------------------
# ABC notation helpers
# ---------------------------------------------------------------------------
_PITCH_CLASS_TO_ABC = {
    0: ("C", ""),  1: ("C", "^"),  2: ("D", ""),  3: ("D", "^"),
    4: ("E", ""),  5: ("F", ""),   6: ("F", "^"), 7: ("G", ""),
    8: ("G", "^"), 9: ("A", ""),  10: ("A", "^"), 11: ("B", ""),
}
_FIFTHS_TO_KEY = {
    -7: "Cb", -6: "Gb", -5: "Db", -4: "Ab", -3: "Eb", -2: "Bb", -1: "F",
     0: "C",   1: "G",  2: "D",  3: "A",  4: "E",  5: "B",  6: "F#", 7: "C#",
}
_UNITS_PER_BEAT = 4  # L:1/16 → 1 unit = 0.25 quarter-note beats

def midi_to_abc_pitch(midi_note):
    pc = midi_note % 12
    octave = midi_note // 12 - 1  # MIDI 60 → octave 4
    letter, acc = _PITCH_CLASS_TO_ABC[pc]
    if octave >= 5:
        nl = letter.lower() + "'" * (octave - 5)
    elif octave == 4:
        nl = letter
    elif octave == 3:
        nl = letter + ","
    else:
        nl = letter + "," * (4 - octave)
    return acc + nl

def beats_to_abc_dur(dur_beats):
    units = max(1, round(dur_beats * _UNITS_PER_BEAT))
    return "" if units == 1 else str(units)

def to_abc(title, tempo_bpm, beats, beat_type, fifths, mode, melody):
    key = _FIFTHS_TO_KEY.get(fifths, "C") + ("m" if mode == "minor" else "")
    lines = [
        "X:1", f"T:{title}", f"M:{beats}/{beat_type}",
        "L:1/16", f"Q:1/4={int(tempo_bpm)}", f"K:{key}",
    ]
    raw = []
    cursor = 0.0
    measure_len = float(beats)
    for n in sorted(melody, key=lambda x: x["start_beat"]):
        s, d, m = float(n["start_beat"]), float(n["duration_beats"]), int(n["midi_note"])
        if s > cursor + 0.001:
            raw.append(("z", s - cursor))
        raw.append((midi_to_abc_pitch(m) if m > 0 else "z", d))
        cursor = s + d
    # Split at measure boundaries
    flat, pos = [], 0.0
    for pitch, dur in raw:
        rem = dur
        while rem > 0.001:
            midx = int(pos / measure_len)
            mend = (midx + 1) * measure_len
            chunk = min(rem, mend - pos)
            flat.append((pitch, chunk))
            pos += chunk; rem -= chunk
    # Group into measures
    measures, cur_m, cur_tot = [], [], 0.0
    for pitch, dur in flat:
        cur_m.append((pitch, dur)); cur_tot += dur
        if abs(cur_tot - measure_len) < 0.001:
            measures.append(cur_m); cur_m, cur_tot = [], 0.0
    if cur_m:
        if cur_tot < measure_len - 0.001:
            cur_m.append(("z", measure_len - cur_tot))
        measures.append(cur_m)
    def render(m):
        return " ".join(
            (f"z{beats_to_abc_dur(d)}" if p == "z" else f"{p}{beats_to_abc_dur(d)}")
            for p, d in m
        )
    body = []
    for i in range(0, len(measures), 4):
        body.append(" | ".join(render(m) for m in measures[i:i+4]) + " |")
    lines += body
    return "\n".join(lines) + "\n"
```

### Full `analyze_audio.py` template

```python
import numpy as np
import librosa

AUDIO_PATH = "uploaded_audio.mp3"
OUT_PATH = "analysis.abc"

TICKS_PER_BEAT = 480
QUANTIZE_GRID = 0.25  # 1/16th note in beats

# --- ABC helpers (see SKILL.md) ---
_PITCH_CLASS_TO_ABC = {
    0: ("C", ""),  1: ("C", "^"),  2: ("D", ""),  3: ("D", "^"),
    4: ("E", ""),  5: ("F", ""),   6: ("F", "^"), 7: ("G", ""),
    8: ("G", "^"), 9: ("A", ""),  10: ("A", "^"), 11: ("B", ""),
}
_FIFTHS_TO_KEY = {
    -7: "Cb", -6: "Gb", -5: "Db", -4: "Ab", -3: "Eb", -2: "Bb", -1: "F",
     0: "C",   1: "G",  2: "D",  3: "A",  4: "E",  5: "B",  6: "F#", 7: "C#",
}
_UNITS_PER_BEAT = 4

def midi_to_abc_pitch(midi_note):
    pc = midi_note % 12
    octave = midi_note // 12 - 1
    letter, acc = _PITCH_CLASS_TO_ABC[pc]
    if octave >= 5:
        nl = letter.lower() + "'" * (octave - 5)
    elif octave == 4:
        nl = letter
    elif octave == 3:
        nl = letter + ","
    else:
        nl = letter + "," * (4 - octave)
    return acc + nl

def beats_to_abc_dur(dur_beats):
    units = max(1, round(dur_beats * _UNITS_PER_BEAT))
    return "" if units == 1 else str(units)

def to_abc(title, tempo_bpm, beats, beat_type, fifths, mode, melody):
    key = _FIFTHS_TO_KEY.get(fifths, "C") + ("m" if mode == "minor" else "")
    lines = [
        "X:1", f"T:{title}", f"M:{beats}/{beat_type}",
        "L:1/16", f"Q:1/4={int(tempo_bpm)}", f"K:{key}",
    ]
    raw = []
    cursor = 0.0
    measure_len = float(beats)
    for n in sorted(melody, key=lambda x: x["start_beat"]):
        s, d, m = float(n["start_beat"]), float(n["duration_beats"]), int(n["midi_note"])
        if s > cursor + 0.001:
            raw.append(("z", s - cursor))
        raw.append((midi_to_abc_pitch(m) if m > 0 else "z", d))
        cursor = s + d
    flat, pos = [], 0.0
    for pitch, dur in raw:
        rem = dur
        while rem > 0.001:
            midx = int(pos / measure_len)
            mend = (midx + 1) * measure_len
            chunk = min(rem, mend - pos)
            flat.append((pitch, chunk))
            pos += chunk; rem -= chunk
    measures, cur_m, cur_tot = [], [], 0.0
    for pitch, dur in flat:
        cur_m.append((pitch, dur)); cur_tot += dur
        if abs(cur_tot - measure_len) < 0.001:
            measures.append(cur_m); cur_m, cur_tot = [], 0.0
    if cur_m:
        if cur_tot < measure_len - 0.001:
            cur_m.append(("z", measure_len - cur_tot))
        measures.append(cur_m)
    def render(m):
        return " ".join(
            (f"z{beats_to_abc_dur(d)}" if p == "z" else f"{p}{beats_to_abc_dur(d)}")
            for p, d in m
        )
    body = []
    for i in range(0, len(measures), 4):
        body.append(" | ".join(render(m) for m in measures[i:i+4]) + " |")
    lines += body
    return "\n".join(lines) + "\n"

# --- Melody helpers ---

def quantize(value, grid):
    return round(value / grid) * grid

def get_pitch_for_segment(start_time, end_time, pyin_midi_float, pyin_voiced_flag, duration):
    n_frames = len(pyin_midi_float)
    if duration == 0 or n_frames == 0:
        return 0, False
    start_idx = max(0, int((start_time / duration) * n_frames))
    end_idx   = min(n_frames, int((end_time / duration) * n_frames))
    if start_idx >= end_idx:
        return 0, False
    voiced = [p for p, v in zip(pyin_midi_float[start_idx:end_idx],
                                 pyin_voiced_flag[start_idx:end_idx]) if v]
    if not voiced:
        return 0, False
    return int(round(float(np.median(voiced)))), True

def get_velocity(start_time, end_time, rms, duration):
    n_frames = len(rms)
    if duration == 0 or n_frames == 0:
        return 80
    start_idx = max(0, int((start_time / duration) * n_frames))
    end_idx   = min(n_frames, int((end_time / duration) * n_frames))
    if start_idx >= end_idx:
        return 80
    avg_rms = float(np.mean(rms[start_idx:end_idx]))
    return int(min(127, max(40, avg_rms * 400)))

def main():
    try:
        y, sr = librosa.load(AUDIO_PATH, sr=None, mono=True)
    except Exception as e:
        print(f"Error loading audio: {e}")
        return

    duration = float(librosa.get_duration(y=y, sr=sr))

    tempo, beats = librosa.beat.beat_track(y=y, sr=sr)
    bpm = float(tempo)
    if bpm <= 0:
        bpm = 120.0

    onset_frames = librosa.onset.onset_detect(y=y, sr=sr, backtrack=False)
    onset_times  = librosa.frames_to_time(onset_frames, sr=sr).tolist()

    f0, voiced_flag, _ = librosa.pyin(
        y,
        fmin=librosa.note_to_hz("C2"),
        fmax=librosa.note_to_hz("C7"),
        sr=sr,
    )
    midi_float   = np.nan_to_num(librosa.hz_to_midi(f0), nan=0.0)
    voiced_flag  = voiced_flag.astype(bool)

    rms = librosa.feature.rms(y=y)[0]

    # Build melody from onset segments
    boundaries = sorted(set([0.0] + onset_times + [duration]))
    raw_notes = []
    for i in range(len(boundaries) - 1):
        t0, t1 = boundaries[i], boundaries[i + 1]
        if t1 - t0 < 0.05:
            continue
        midi_note, voiced = get_pitch_for_segment(t0, t1, midi_float, voiced_flag, duration)
        if not voiced or midi_note <= 0:
            continue
        velocity  = get_velocity(t0, t1, rms, duration)
        start_b   = quantize(t0 * (bpm / 60.0), QUANTIZE_GRID)
        dur_b     = quantize((t1 - t0) * (bpm / 60.0), QUANTIZE_GRID) or QUANTIZE_GRID
        raw_notes.append({"start_beat": start_b, "duration_beats": dur_b,
                          "midi_note": midi_note, "velocity": velocity})

    # Resolve overlaps
    raw_notes.sort(key=lambda x: x["start_beat"])
    clean = []
    if raw_notes:
        cur = raw_notes[0]
        for nxt in raw_notes[1:]:
            if cur["start_beat"] + cur["duration_beats"] > nxt["start_beat"]:
                cur["duration_beats"] = max(QUANTIZE_GRID,
                                            nxt["start_beat"] - cur["start_beat"])
            if cur["duration_beats"] > 0:
                clean.append(cur)
            cur = nxt
        clean.append(cur)

    # Split notes at measure boundaries (4 beats per measure)
    melody = []
    for note in clean:
        s, d = note["start_beat"], note["duration_beats"]
        m, v = note["midi_note"], note["velocity"]
        while True:
            m_end = (int(s // 4) + 1) * 4
            if s + d > m_end:
                split_d = m_end - s
                if split_d > 0:
                    melody.append({"start_beat": round(s, 4), "duration_beats": round(split_d, 4),
                                   "midi_note": m, "velocity": v})
                d -= split_d; s = m_end
                if d <= 0:
                    break
            else:
                melody.append({"start_beat": round(s, 4), "duration_beats": round(d, 4),
                               "midi_note": m, "velocity": v})
                break

    abc_text = to_abc(
        title="Transcription",
        tempo_bpm=bpm,
        beats=4, beat_type=4,
        fifths=0, mode="major",
        melody=melody,
    )

    with open(OUT_PATH, "w") as f:
        f.write(abc_text)

    print(f"Wrote {OUT_PATH}")

if __name__ == "__main__":
    main()
```

---

## Step 2: Write `score.json` (monophonic melody) from `analysis.abc`

Parse `analysis.abc` to recover melody notes and metadata, then write
`score.json` following this schema:

```json
{
  "version": "0.1",
  "title": "optional",
  "tempo_bpm": 68,
  "time_signature": { "beats": 4, "beat_type": 4 },
  "ticks_per_beat": 480,
  "quantization": { "grid": "1/16", "swing": 0.0 },
  "key_signature": { "fifths": 0, "mode": "major" },
  "melody": [
    { "start_beat": 0.0, "duration_beats": 0.5, "midi_note": 71, "velocity": 85 }
  ]
}
```

Rules:
- Notes are sorted by `start_beat`.
- No overlap: for consecutive notes A and B, `A.start_beat + A.duration_beats <= B.start_beat`.
- `midi_note` integer in `[0..127]`. Use `midi_note=0` only for explicit rests (prefer leaving gaps).
- `velocity` integer in `[1..127]`.

### ABC parsing helpers (embed in `create_score.py`)

```python
import re

_NOTE_TO_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_KEY_TO_FIFTHS = {
    "Cb": -7, "Gb": -6, "Db": -5, "Ab": -4, "Eb": -3, "Bb": -2, "F": -1,
    "C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5, "F#": 6, "C#": 7,
}
_UNITS_PER_BEAT = 4  # L:1/16

def abc_pitch_to_midi(token):
    token = token.strip()
    if not token or token[0] == "z":
        return 0
    i, shift = 0, 0
    while i < len(token) and token[i] in "^_=":
        shift += 1 if token[i] == "^" else (-1 if token[i] == "_" else 0)
        i += 1
    if i >= len(token) or token[i].upper() not in _NOTE_TO_PC:
        return 0
    letter = token[i]; is_lower = letter.islower(); i += 1
    apos = token.count("'"); commas = token.count(",")
    octave = (5 if is_lower else 4) + apos - commas
    return max(0, min(127, (octave + 1) * 12 + (_NOTE_TO_PC[letter.upper()] + shift) % 12))

def abc_dur_to_beats(s):
    if not s: return 1.0 / _UNITS_PER_BEAT
    if "/" in s:
        p = s.split("/"); n = int(p[0]) if p[0] else 1; d = int(p[1]) if p[1] else 2
        return (n / d) / _UNITS_PER_BEAT
    return int(s) / _UNITS_PER_BEAT

def from_abc(abc_text):
    headers, body_lines, past_key = {}, [], False
    for line in abc_text.splitlines():
        line = line.strip()
        if not line or line.startswith("%"): continue
        m = re.match(r"^([A-Za-z]):\s*(.*)", line)
        if m:
            headers[m.group(1)] = m.group(2).strip()
            if m.group(1) == "K": past_key = True
        elif past_key:
            body_lines.append(line)
    q = headers.get("Q", "1/4=120")
    qm = re.search(r"=\s*(\d+)", q)
    tempo = int(qm.group(1)) if qm else 120
    mm = re.match(r"(\d+)/(\d+)", headers.get("M", "4/4"))
    beats, beat_type = (int(mm.group(1)), int(mm.group(2))) if mm else (4, 4)
    ks = headers.get("K", "C")
    mode = "minor" if ks.endswith("m") else "major"
    fifths = _KEY_TO_FIFTHS.get(ks[:-1] if ks.endswith("m") else ks, 0)
    body = re.sub(r"\|+", " ", " ".join(body_lines))
    melody, beat = [], 0.0
    NOTE_RE = re.compile(r"([_^=]*)([A-Ga-g])([,']*)(\d*(?:/\d*)?)")
    REST_RE = re.compile(r"z(\d*(?:/\d*)?)")
    i = 0
    while i < len(body):
        if body[i].isspace(): i += 1; continue
        rm = REST_RE.match(body, i)
        if rm: beat += abc_dur_to_beats(rm.group(1)); i = rm.end(); continue
        nm = NOTE_RE.match(body, i)
        if nm:
            midi = abc_pitch_to_midi(nm.group(1) + nm.group(2) + nm.group(3))
            dur  = abc_dur_to_beats(nm.group(4))
            if midi > 0 and dur > 0:
                melody.append({"start_beat": round(beat, 6), "duration_beats": round(dur, 6),
                               "midi_note": midi, "velocity": 80})
            beat += dur; i = nm.end(); continue
        i += 1
    return {
        "version": "0.1", "title": headers.get("T", "Transcription"),
        "tempo_bpm": tempo, "time_signature": {"beats": beats, "beat_type": beat_type},
        "ticks_per_beat": 480, "quantization": {"grid": "1/16", "swing": 0.0},
        "key_signature": {"fifths": fifths, "mode": mode}, "melody": melody,
    }
```

### Full `create_score.py` template

```python
import json
import re

ANALYSIS_PATH = "analysis.abc"
OUT_PATH = "score.json"

_NOTE_TO_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_KEY_TO_FIFTHS = {
    "Cb": -7, "Gb": -6, "Db": -5, "Ab": -4, "Eb": -3, "Bb": -2, "F": -1,
    "C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5, "F#": 6, "C#": 7,
}
_UNITS_PER_BEAT = 4

def abc_pitch_to_midi(token):
    token = token.strip()
    if not token or token[0] == "z":
        return 0
    i, shift = 0, 0
    while i < len(token) and token[i] in "^_=":
        shift += 1 if token[i] == "^" else (-1 if token[i] == "_" else 0)
        i += 1
    if i >= len(token) or token[i].upper() not in _NOTE_TO_PC:
        return 0
    letter = token[i]; is_lower = letter.islower(); i += 1
    apos = token.count("'"); commas = token.count(",")
    octave = (5 if is_lower else 4) + apos - commas
    return max(0, min(127, (octave + 1) * 12 + (_NOTE_TO_PC[letter.upper()] + shift) % 12))

def abc_dur_to_beats(s):
    if not s: return 1.0 / _UNITS_PER_BEAT
    if "/" in s:
        p = s.split("/"); n = int(p[0]) if p[0] else 1; d = int(p[1]) if p[1] else 2
        return (n / d) / _UNITS_PER_BEAT
    return int(s) / _UNITS_PER_BEAT

def from_abc(abc_text):
    headers, body_lines, past_key = {}, [], False
    for line in abc_text.splitlines():
        line = line.strip()
        if not line or line.startswith("%"): continue
        m = re.match(r"^([A-Za-z]):\s*(.*)", line)
        if m:
            headers[m.group(1)] = m.group(2).strip()
            if m.group(1) == "K": past_key = True
        elif past_key:
            body_lines.append(line)
    q = headers.get("Q", "1/4=120")
    qm = re.search(r"=\s*(\d+)", q)
    tempo = int(qm.group(1)) if qm else 120
    mm = re.match(r"(\d+)/(\d+)", headers.get("M", "4/4"))
    beats, beat_type = (int(mm.group(1)), int(mm.group(2))) if mm else (4, 4)
    ks = headers.get("K", "C")
    mode = "minor" if ks.endswith("m") else "major"
    fifths = _KEY_TO_FIFTHS.get(ks[:-1] if ks.endswith("m") else ks, 0)
    body = re.sub(r"\|+", " ", " ".join(body_lines))
    melody, beat = [], 0.0
    NOTE_RE = re.compile(r"([_^=]*)([A-Ga-g])([,']*)(\d*(?:/\d*)?)")
    REST_RE = re.compile(r"z(\d*(?:/\d*)?)")
    i = 0
    while i < len(body):
        if body[i].isspace(): i += 1; continue
        rm = REST_RE.match(body, i)
        if rm: beat += abc_dur_to_beats(rm.group(1)); i = rm.end(); continue
        nm = NOTE_RE.match(body, i)
        if nm:
            midi = abc_pitch_to_midi(nm.group(1) + nm.group(2) + nm.group(3))
            dur  = abc_dur_to_beats(nm.group(4))
            if midi > 0 and dur > 0:
                melody.append({"start_beat": round(beat, 6), "duration_beats": round(dur, 6),
                               "midi_note": midi, "velocity": 80})
            beat += dur; i = nm.end(); continue
        i += 1
    return {
        "version": "0.1", "title": headers.get("T", "Transcription"),
        "tempo_bpm": tempo, "time_signature": {"beats": beats, "beat_type": beat_type},
        "ticks_per_beat": 480, "quantization": {"grid": "1/16", "swing": 0.0},
        "key_signature": {"fifths": fifths, "mode": mode}, "melody": melody,
    }

def main():
    with open(ANALYSIS_PATH, "r") as f:
        abc_text = f.read()

    score = from_abc(abc_text)

    with open(OUT_PATH, "w") as f:
        json.dump(score, f, indent=2)

    print(f"Wrote {OUT_PATH}")

if __name__ == "__main__":
    main()
```

---

## Step 3: Render `score.musicxml` deterministically from `score.json`

Write `render_musicxml.py` that reads `score.json` and writes `score.musicxml`.

Requirements:
- MusicXML `divisions` must equal `ticks_per_beat` (480).
- Measure length (in divisions): `beats * divisions` (4 * 480 = 1920).
- Fill gaps with `<rest/>` notes so each measure sums to exactly 1920 divisions.
- Convert `midi_note` to MusicXML `<step>`, optional `<alter>`, `<octave>`.
- Support durations in multiples of 120 divisions (1/16 grid). Support dotted notes:
  - 360 = dotted eighth (`<type>eighth</type><dot/>`)
  - 720 = dotted quarter
  - 1440 = dotted half

Template:

```python
import json
from dataclasses import dataclass

SCORE_PATH = "score.json"
OUT_PATH = "score.musicxml"

DIVISIONS = 480  # must match score.json ticks_per_beat

PITCH_CLASS_TO_STEP_ALTER = {
    0: ("C", 0),  1: ("C", 1),
    2: ("D", 0),  3: ("D", 1),
    4: ("E", 0),
    5: ("F", 0),  6: ("F", 1),
    7: ("G", 0),  8: ("G", 1),
    9: ("A", 0), 10: ("A", 1),
    11: ("B", 0),
}

def midi_to_pitch(midi_note: int):
    octave = (midi_note // 12) - 1
    pc = midi_note % 12
    step, alter = PITCH_CLASS_TO_STEP_ALTER[pc]
    return step, alter, octave

def duration_to_type_and_dots(duration_div: int):
    # returns (type_str, dots_count) or (None, 0)
    base = {
        120: ("16th", 0),
        240: ("eighth", 0),
        480: ("quarter", 0),
        960: ("half", 0),
        1920: ("whole", 0),
        360: ("eighth", 1),
        720: ("quarter", 1),
        1440: ("half", 1),
    }
    return base.get(duration_div, (None, 0))

def xml_escape(s: str) -> str:
    return (
        s.replace("&", "&amp;")
         .replace("<", "&lt;")
         .replace(">", "&gt;")
         .replace("\"", "&quot;")
         .replace("'", "&apos;")
    )

def main():
    with open(SCORE_PATH, "r") as f:
        score = json.load(f)

    beats = int(score["time_signature"]["beats"])
    beat_type = int(score["time_signature"]["beat_type"])
    divisions = int(score["ticks_per_beat"])
    assert divisions == DIVISIONS

    measure_div = beats * divisions
    title = score.get("title") or "Transcription"
    fifths = int(score.get("key_signature", {}).get("fifths", 0))

    melody = list(score["melody"])
    melody.sort(key=lambda n: n["start_beat"])

    # Build a timeline of segments (rests + notes) in divisions
    events = []
    for n in melody:
        start_div = int(round(float(n["start_beat"]) * divisions))
        dur_div = int(round(float(n["duration_beats"]) * divisions))
        events.append((start_div, dur_div, int(n["midi_note"])))

    total_end = 0
    if events:
        total_end = max(s + d for (s, d, _) in events)

    # Round total length up to full measures
    if total_end % measure_div != 0:
        total_end = ((total_end // measure_div) + 1) * measure_div

    # Create per-measure content
    measures = []
    idx = 0
    for measure_start in range(0, total_end, measure_div):
        measure_end = measure_start + measure_div
        cursor = measure_start
        parts = []

        while idx < len(events) and events[idx][0] < measure_end:
            start_div, dur_div, midi_note = events[idx]
            if start_div < measure_start:
                start_div = measure_start
            if start_div > cursor:
                parts.append(("rest", start_div - cursor, None))
                cursor = start_div

            end_div = min(start_div + dur_div, measure_end)
            note_dur = end_div - start_div
            parts.append(("note", note_dur, midi_note))
            cursor = end_div
            idx += 1

        if cursor < measure_end:
            parts.append(("rest", measure_end - cursor, None))

        measures.append(parts)

    # Render MusicXML
    lines = []
    lines.append('<?xml version="1.0" encoding="UTF-8"?>')
    lines.append('<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN" "http://www.musicxml.org/dtds/partwise.dtd">')
    lines.append('<score-partwise version="4.0">')
    lines.append(f"  <movement-title>{xml_escape(title)}</movement-title>")
    lines.append("  <part-list>")
    lines.append('    <score-part id="P1"><part-name>Piano</part-name></score-part>')
    lines.append("  </part-list>")
    lines.append('  <part id="P1">')

    for i, parts in enumerate(measures, start=1):
        lines.append(f'    <measure number="{i}">')
        if i == 1:
            lines.append("      <attributes>")
            lines.append(f"        <divisions>{divisions}</divisions>")
            lines.append("        <key>")
            lines.append(f"          <fifths>{fifths}</fifths>")
            lines.append("        </key>")
            lines.append("        <time>")
            lines.append(f"          <beats>{beats}</beats>")
            lines.append(f"          <beat-type>{beat_type}</beat-type>")
            lines.append("        </time>")
            lines.append("        <clef><sign>G</sign><line>2</line></clef>")
            lines.append("      </attributes>")

        for kind, dur_div, midi_note in parts:
            type_str, dots = duration_to_type_and_dots(dur_div)
            lines.append("      <note>")
            if kind == "rest":
                lines.append("        <rest/>")
            else:
                step, alter, octave = midi_to_pitch(int(midi_note))
                lines.append("        <pitch>")
                lines.append(f"          <step>{step}</step>")
                if alter != 0:
                    lines.append(f"          <alter>{alter}</alter>")
                lines.append(f"          <octave>{octave}</octave>")
                lines.append("        </pitch>")
            lines.append(f"        <duration>{dur_div}</duration>")
            if type_str is not None:
                lines.append(f"        <type>{type_str}</type>")
                for _ in range(dots):
                    lines.append("        <dot/>")
            lines.append("      </note>")

        lines.append("    </measure>")

    lines.append("  </part>")
    lines.append("</score-partwise>")

    with open(OUT_PATH, "w") as f:
        f.write("\n".join(lines))

    print(f"Wrote {OUT_PATH}")

if __name__ == "__main__":
    main()
```

---

## Step 4: Render `output.mid` deterministically from `score.json` (Mido)

Write `score_to_midi.py` that reads `score.json` and writes `output.mid`.

Instrument:
- Use General MIDI `program_change` with `program=0` (Acoustic Grand Piano) on channel 0.

Template:

```python
import json
from mido import MidiFile, MidiTrack, Message, MetaMessage, bpm2tempo

SCORE_PATH = "score.json"
OUT_PATH = "output.mid"

def main():
    with open(SCORE_PATH, "r") as f:
        score = json.load(f)

    tempo_bpm = float(score["tempo_bpm"])
    beats = int(score["time_signature"]["beats"])
    beat_type = int(score["time_signature"]["beat_type"])
    tpq = int(score["ticks_per_beat"])

    mid = MidiFile(ticks_per_beat=tpq)
    track = MidiTrack()
    mid.tracks.append(track)

    track.append(MetaMessage("set_tempo", tempo=bpm2tempo(tempo_bpm), time=0))
    track.append(MetaMessage("time_signature", numerator=beats, denominator=beat_type, time=0))
    track.append(Message("program_change", program=0, channel=0, time=0))

    events = []
    for n in sorted(score["melody"], key=lambda x: x["start_beat"]):
        midi_note = int(n["midi_note"])
        if midi_note <= 0:
            continue
        start_tick = int(round(float(n["start_beat"]) * tpq))
        dur_tick = int(round(float(n["duration_beats"]) * tpq))
        end_tick = start_tick + max(1, dur_tick)
        vel = int(n.get("velocity", 80))
        vel = max(1, min(127, vel))

        events.append((start_tick, Message("note_on", note=midi_note, velocity=vel, channel=0)))
        events.append((end_tick, Message("note_off", note=midi_note, velocity=0, channel=0)))

    events.sort(key=lambda x: x[0])

    last = 0
    for t, msg in events:
        msg.time = max(0, t - last)
        track.append(msg)
        last = t

    mid.save(OUT_PATH)
    print(f"Wrote {OUT_PATH}")

if __name__ == "__main__":
    main()
```
