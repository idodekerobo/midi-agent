# Music Transcription Agent

A FastAPI backend + Next.js frontend that transcribes an uploaded audio file into a playable MIDI file using an AI agent powered by Google Gemini.

## How it works

The backend agent runs a deterministic four-step pipeline for every uploaded audio file:

```
uploaded_audio.mp3
      │
      ▼
  Step 1: analysis.json   (librosa: tempo, beats, onsets, pyin pitch, RMS)
      │
      ▼
  Step 2: score.abc        (monophonic melody in ABC notation, L:1/16 grid)
      │
      ▼
  Step 3: output.mid       (MIDI file rendered from score.abc via abc_utils)
```

### Canonical output artifacts

| File | Description |
|------|-------------|
| `analysis.json` | Raw audio features (tempo, beat times, pyin pitch contour, RMS) |
| `score.abc` | Monophonic melody in [ABC notation](https://abcnotation.com/); this is the **canonical intermediate representation** |
| `output.mid` | Final MIDI output (Acoustic Grand Piano, ticks_per_beat=480) |

> **Note:** `score.json` and `score.musicxml` are **not** produced by the current pipeline. They appear only in the historical `example_output*/` directories, which are preserved as reference runs from earlier agent versions and are **not** the source of truth.

## Repository layout

```
backend/               FastAPI app + agent tools
  main.py              Agent setup, system prompt, API endpoints
  abc_utils.py         ABC ↔ MIDI conversion utilities
  skills/
    create_midi/
      SKILL.md         Step-by-step skill definition the agent can read
  tests/
    test_abc_utils.py  Pytest suite for ABC conversions

frontend/              Next.js UI (not modified by this pipeline)

example_output/                   Historical v1 agent run
example_output_v3/                Historical v3 agent run (score.json era)
example_output_v3_hotlingbling/   Historical v3 run on "Hotline Bling"
```

## ABC notation format

`score.abc` follows this structure:

```abc
X:1
T:Transcription
M:4/4
L:1/16
Q:1/4=120
K:C
C4 E4 G4 c4 z8 G4 E4 C8
```

- `L:1/16` — unit note length is a sixteenth note
- `Q:1/4=<bpm>` — quarter-note tempo
- Octave encoding: `C`=C4, `c`=C5, `C,`=C3, `c'`=C6
- Duration multipliers: `C4` = quarter note, `C8` = half note, `C` alone = sixteenth
- `z` = rest with same duration rules

## Running the backend

```bash
cd backend
uv run uvicorn main:app --reload
```

## Running tests

```bash
cd backend
uv run pytest tests/test_abc_utils.py -v
```

## Environment variables

| Variable | Description |
|----------|-------------|
| `GOOGLE_API_KEY` | Gemini API key (required for the agent) |
