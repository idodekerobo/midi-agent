"""Minimal pytest suite for abc_utils.py — covers critical conversions only."""

import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from abc_utils import (
    abc_duration_to_beats,
    abc_to_midi,
    abc_to_midi_note,
    duration_to_abc,
    midi_note_to_abc,
    score_to_abc,
)


# ---------------------------------------------------------------------------
# midi_note_to_abc / abc_to_midi_note round-trips
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("midi, expected_abc", [
    (60, "C"),    # C4
    (72, "c"),    # C5
    (48, "C,"),   # C3
    (61, "^C"),   # C#4
    (84, "c'"),   # C6
    (36, "C,,"),  # C2
])
def test_midi_to_abc_known_notes(midi, expected_abc):
    assert midi_note_to_abc(midi) == expected_abc


@pytest.mark.parametrize("midi", [48, 60, 61, 67, 72, 84, 36])
def test_roundtrip_midi_abc_midi(midi):
    abc_pitch = midi_note_to_abc(midi)
    assert abc_to_midi_note(abc_pitch) == midi


# ---------------------------------------------------------------------------
# duration encoding / decoding
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("beats, expected_mult", [
    (0.25, ""),    # 1 unit  = 1/16
    (0.5,  "2"),   # 2 units = 1/8
    (1.0,  "4"),   # 4 units = quarter
    (2.0,  "8"),   # 8 units = half
    (0.75, "3"),   # 3 units = dotted eighth
])
def test_duration_to_abc(beats, expected_mult):
    assert duration_to_abc(beats) == expected_mult


@pytest.mark.parametrize("mult, expected_beats", [
    ("",   0.25),
    ("2",  0.5),
    ("4",  1.0),
    ("8",  2.0),
    ("3",  0.75),
])
def test_abc_duration_to_beats(mult, expected_beats):
    assert abc_duration_to_beats(mult) == pytest.approx(expected_beats)


# ---------------------------------------------------------------------------
# End-to-end: tiny synthetic score -> abc -> midi
# ---------------------------------------------------------------------------

def _tiny_score():
    return {
        "tempo_bpm": 120,
        "title": "Test",
        "time_signature": {"beats": 4, "beat_type": 4},
        "melody": [
            {"start_beat": 0.0, "duration_beats": 1.0, "midi_note": 60, "velocity": 80},
            {"start_beat": 1.0, "duration_beats": 1.0, "midi_note": 64, "velocity": 80},
            {"start_beat": 2.0, "duration_beats": 1.0, "midi_note": 67, "velocity": 80},
        ],
    }


def test_score_to_abc_header():
    abc = score_to_abc(_tiny_score())
    assert "X:1" in abc
    assert "L:1/16" in abc
    assert "Q:1/4=120" in abc
    assert "K:C" in abc


def test_score_to_abc_notes():
    abc = score_to_abc(_tiny_score())
    # C4 quarter = C4, 1 beat, 4 units -> 'C4'
    assert "C4" in abc
    # E4 quarter -> 'E4'
    assert "E4" in abc
    # G4 quarter -> 'G4'
    assert "G4" in abc


def test_abc_to_midi_note_on_off_count():
    """Each note should produce exactly one note_on and one note_off event."""
    import mido

    abc = score_to_abc(_tiny_score())
    with tempfile.NamedTemporaryFile(suffix=".mid", delete=False) as f:
        out_path = f.name
    try:
        abc_to_midi(abc, out_path)
        mid = mido.MidiFile(out_path)
        track = mid.tracks[0]
        note_ons = [m for m in track if m.type == "note_on" and m.velocity > 0]
        note_offs = [m for m in track if m.type in ("note_off",) or
                     (m.type == "note_on" and m.velocity == 0)]
        assert len(note_ons) == 3, f"Expected 3 note_on, got {len(note_ons)}"
        assert len(note_offs) == 3, f"Expected 3 note_off, got {len(note_offs)}"
    finally:
        os.unlink(out_path)
