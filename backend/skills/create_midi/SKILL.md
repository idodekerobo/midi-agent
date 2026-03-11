# Create `analysis.json` (audio features) → `score.abc` (ABC notation) → `output.mid`

## Goal

From `uploaded_audio.mp3`, produce these files in the working directory:
- `analysis.json` (measured audio features)
- `score.abc` (monophonic melody in ABC notation — canonical intermediate)
- `output.mid` (deterministic MIDI rendering from score.abc)

## Constraints (must follow)
- Output **monophonic melody** only (no overlapping notes).
- Use `time_signature = 4/4` unless there is strong evidence otherwise.
- Quantize to `1/16` grid (beats) and avoid tuplets.
- Do not create `score.json` or `score.musicxml`; the canonical intermediate is `score.abc`.

---

## Step 1: Write `analysis.json` from audio (librosa)

Compute and save:
- `tempo_bpm`
- `beat_times_seconds`
- `onset_times_seconds`
- `pyin_midi_float`, `pyin_voiced_flag`
- `rms`, `rms_times_seconds`

Use this template:

```python
import json
import numpy as np
import librosa

AUDIO_PATH = "uploaded_audio.mp3"
OUT_PATH = "analysis.json"

def to_list(x):
    if isinstance(x, np.ndarray):
        return x.tolist()
    return x

def main():
    y, sr = librosa.load(AUDIO_PATH, sr=None, mono=True)
    duration = float(librosa.get_duration(y=y, sr=sr))

    tempo, beats = librosa.beat.beat_track(y=y, sr=sr)
    beat_times = librosa.frames_to_time(beats, sr=sr)

    onset_frames = librosa.onset.onset_detect(y=y, sr=sr, backtrack=False)
    onset_times = librosa.frames_to_time(onset_frames, sr=sr)

    f0, voiced_flag, voiced_probs = librosa.pyin(
        y,
        fmin=librosa.note_to_hz("C2"),
        fmax=librosa.note_to_hz("C7"),
        sr=sr,
    )

    midi_float = librosa.hz_to_midi(f0)
    midi_float = np.nan_to_num(midi_float, nan=0.0)

    rms = librosa.feature.rms(y=y)[0]
    rms_times = librosa.frames_to_time(np.arange(len(rms)), sr=sr)

    analysis = {
        "audio_path": AUDIO_PATH,
        "sr": int(sr),
        "duration_seconds": duration,
        "tempo_bpm": float(tempo),
        "beat_times_seconds": to_list(beat_times.astype(float)),
        "onset_times_seconds": to_list(onset_times.astype(float)),
        "pyin_midi_float": to_list(midi_float.astype(float)),
        "pyin_voiced_flag": to_list(voiced_flag.astype(bool)),
        "pyin_voiced_probs": to_list(voiced_probs.astype(float)),
        "rms": to_list(rms.astype(float)),
        "rms_times_seconds": to_list(rms_times.astype(float)),
    }

    with open(OUT_PATH, "w") as f:
        json.dump(analysis, f, indent=2)

    print(f"Wrote {OUT_PATH}")

if __name__ == "__main__":
    main()
```

---

## Step 2: Write `score.abc` (monophonic melody in ABC notation)

Use `analysis.json` + audio to produce `score.abc`.

### ABC notation rules (L:1/16 unit)

**Header** (must appear exactly like this):
```
X:1
T:Transcription
M:4/4
L:1/16
Q:1/4=<tempo_bpm>
K:C
```

**Pitch encoding** (L:1/16):
| Pitch | Example | MIDI |
|-------|---------|------|
| Octave 4 | `C D E F G A B` | 60–71 |
| Octave 5 | `c d e f g a b` | 72–83 |
| Octave 3 | `C, D, E,` | 48–59 |
| Octave 6 | `c' d' e'` | 84–95 |
| Sharp | `^C ^D ^F ^G ^A` | +1 semitone |
| Flat  | `_D _E _G _A _B` | -1 semitone |

**Duration multipliers** (L:1/16 = 1 unit = 1/16 note = 0.25 beats):
| Beats | Units | ABC token (example) |
|-------|-------|---------------------|
| 0.25  | 1     | `C`  (no suffix)    |
| 0.5   | 2     | `C2`                |
| 0.75  | 3     | `C3` (dotted 1/8)   |
| 1.0   | 4     | `C4`                |
| 2.0   | 8     | `C8`                |
| 4.0   | 16    | `C16`               |

**Rests**: Use `z` with the same duration rules: `z`, `z2`, `z4`, etc.

### Scoring rules
- Use `onset_times_seconds` as candidate note boundaries.
- For each onset segment, choose pitch from `pyin_midi_float` where `pyin_voiced_flag` is True (median/mode).
- Map `rms` to relative loudness but encode only pitch + duration in ABC (velocity is fixed at 64).
- Remove very short notes (< 1/16 note ≈ 0.10 s at 120 BPM).
- No note may overlap the next; leave gaps as rests.

Template (`create_score_abc.py`):

```python
import json
import numpy as np

ANALYSIS_PATH = "analysis.json"
OUT_PATH = "score.abc"

GRID = 1 / 16  # quantization in beats

def quantize(value, grid):
    return round(value / grid) * grid

def seconds_to_beats(t_sec, tempo_bpm):
    return t_sec * (tempo_bpm / 60.0)

def duration_to_abc_mult(duration_beats):
    """Return integer multiplier string for L:1/16."""
    units = max(1, round(duration_beats * 4))  # 4 units per beat
    return "" if units == 1 else str(units)

def midi_to_abc_pitch(midi_note):
    """Convert integer MIDI note to ABC pitch string."""
    PC = ['C', '^C', 'D', '^D', 'E', 'F', '^F', 'G', '^G', 'A', '^A', 'B']
    pc = midi_note % 12
    octave = midi_note // 12 - 1
    name = PC[pc]
    def lower(n):
        return ('^' + n[1:].lower()) if n.startswith('^') else n.lower()
    if octave == 4:
        return name
    if octave == 5:
        return lower(name)
    if octave > 5:
        return lower(name) + "'" * (octave - 5)
    if octave == 3:
        return name + ","
    return name + "," * (4 - octave)

def main():
    with open(ANALYSIS_PATH) as f:
        analysis = json.load(f)

    tempo_bpm = float(analysis["tempo_bpm"])
    onset_times = np.array(analysis["onset_times_seconds"])
    pyin_midi = np.array(analysis["pyin_midi_float"])
    voiced = np.array(analysis["pyin_voiced_flag"])
    rms_times = np.array(analysis["rms_times_seconds"])
    duration_sec = float(analysis["duration_seconds"])

    # Build segments from onsets
    boundaries = list(onset_times)
    if not boundaries or boundaries[0] > 0.1:
        boundaries.insert(0, 0.0)
    boundaries.append(duration_sec)

    notes = []
    for i in range(len(boundaries) - 1):
        t_start = boundaries[i]
        t_end = min(boundaries[i + 1], duration_sec)
        if t_end - t_start < 0.05:
            continue

        # Find voiced frames in this segment
        mask = (rms_times >= t_start) & (rms_times < t_end) & voiced
        if not np.any(mask):
            continue

        midi_vals = pyin_midi[mask]
        midi_vals = midi_vals[midi_vals > 0]
        if len(midi_vals) == 0:
            continue
        midi_note = int(round(float(np.median(midi_vals))))
        if not (21 <= midi_note <= 108):
            continue

        start_beat = quantize(seconds_to_beats(t_start, tempo_bpm), GRID)
        dur_beats = quantize(seconds_to_beats(t_end - t_start, tempo_bpm), GRID)
        dur_beats = max(GRID, dur_beats)

        notes.append((start_beat, dur_beats, midi_note))

    # Enforce monophonic (no overlap)
    clean = []
    cursor = 0.0
    for start, dur, midi in notes:
        start = max(start, cursor)
        if dur <= 0:
            continue
        clean.append((start, dur, midi))
        cursor = start + dur

    # Build ABC tokens
    tokens = []
    pos = 0.0
    for start, dur, midi in clean:
        if start > pos + 1e-6:
            rest_mult = duration_to_abc_mult(start - pos)
            tokens.append("z" + rest_mult)
        tokens.append(midi_to_abc_pitch(midi) + duration_to_abc_mult(dur))
        pos = start + dur

    abc = "\n".join([
        "X:1",
        "T:Transcription",
        "M:4/4",
        "L:1/16",
        f"Q:1/4={int(round(tempo_bpm))}",
        "K:C",
        " ".join(tokens),
    ])

    with open(OUT_PATH, "w") as f:
        f.write(abc)
    print(f"Wrote {OUT_PATH}")

if __name__ == "__main__":
    main()
```

---

## Step 3: Render `output.mid` from `score.abc`

Use the `abc_utils` module from the backend to convert `score.abc` to `output.mid`.

Write `abc_to_midi.py`:

```python
import sys
sys.path.insert(0, '..')  # expose backend/abc_utils.py
from abc_utils import abc_to_midi

with open('score.abc') as f:
    abc_text = f.read()

abc_to_midi(abc_text, 'output.mid', ticks_per_beat=480)
print("Wrote output.mid")
```

Run with:
```
python abc_to_midi.py
```

This sets:
- Tempo from the Q: header line
- Instrument: program=0 (Acoustic Grand Piano) on channel 0
- ticks_per_beat=480
