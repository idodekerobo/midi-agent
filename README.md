# midi-agent

An AI agent that transcribes audio to a monophonic piano MIDI file using ABC notation as the canonical intermediate representation.

## Pipeline

```
audio file (uploaded_audio.mp3)
    ↓
analyze_audio.py   →  analysis.json    (librosa features: tempo, onsets, pitch, RMS)
    ↓
create_abc.py      →  score.abc        (ABC notation — monophonic melody)
    ↓
abc_to_midi.py     →  output.mid       (MIDI via mido — Acoustic Grand Piano)
```

## Quick Start

### Backend

Requires Python ≥ 3.11 and [uv](https://github.com/astral-sh/uv).

```bash
cd backend
uv sync
cp .env.example .env   # add GOOGLE_API_KEY
uvicorn main:app --reload
```

The API is then available at `http://localhost:8000`.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`, upload an audio file, and chat with the agent.

## Example Pipeline (manual)

All scripts are in `example_output_v3/` and can be run against an audio file:

```bash
cd example_output_v3

# 1. Analyse audio → analysis.json
python analyze_audio.py

# 2. Build ABC score → score.abc
python create_abc.py

# 3. Render MIDI → output.mid
python abc_to_midi.py
```

### Artifacts produced

| File | Description |
|------|-------------|
| `analysis.json` | Raw librosa features (tempo, onsets, pitch contour, RMS) |
| `score.abc` | ABC notation — canonical monophonic melody |
| `output.mid` | MIDI file (piano, program 0) |

## ABC Notation Format

`score.abc` uses a small, deterministic subset of ABC:

```abc
X:1
T:Transcription
M:4/4
L:1/16
Q:1/4=120
K:C
z4 c4 d2 e2 | f8 z4 g4 | ...
```

- `L:1/16` — default unit is a sixteenth note (0.25 beats)
- Note lengths are integer multiples of L (e.g. `c4` = quarter note)
- `z<n>` — rest of n sixteenth-note units
- `|` — barline (measure boundary)
- Accidentals: `^` (sharp only)
- Single voice, no chords

## ABC Module (`backend/midi_agent/abc_notation.py`)

Key functions:

```python
from midi_agent.abc_notation import (
    midi_note_to_abc,      # int → str  e.g. 60 → 'c'
    abc_to_midi_note,      # str → int  e.g. "c'" → 72
    beats_to_abc_len,      # float → str  e.g. 1.0 → '4'
    abc_len_to_beats,      # str → float
    score_to_abc,          # score dict → ABC string
    parse_abc_to_events,   # ABC string → event list + metadata
    abc_to_midi,           # ABC string + path → writes .mid file
)
```

## Tests

```bash
cd backend
pip install pytest   # or: uv sync --extra test
pytest tests/ -v
```

## Project Structure

```
.
├── backend/
│   ├── main.py                  # FastAPI app + pydantic-ai agent
│   ├── midi_agent/
│   │   ├── __init__.py
│   │   └── abc_notation.py      # ABC ↔ MIDI utilities
│   ├── tests/
│   │   └── test_abc_notation.py
│   └── skills/
│       └── create_midi/SKILL.md
├── example_output_v3/
│   ├── analyze_audio.py         # audio → analysis.json
│   ├── create_abc.py            # analysis.json → score.abc  (NEW)
│   ├── abc_to_midi.py           # score.abc → output.mid     (NEW)
│   ├── create_score.py          # DEPRECATED (score.json approach)
│   ├── render_musicxml.py       # DEPRECATED
│   └── score_to_midi.py         # DEPRECATED
└── frontend/                    # Next.js UI
```
