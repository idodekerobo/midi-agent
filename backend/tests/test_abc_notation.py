"""
Tests for backend/midi_agent/abc_notation.py

Covers:
  - midi_note_to_abc: pitch token generation
  - abc_to_midi_note: inverse mapping
  - beats_to_abc_len / abc_len_to_beats: roundtrip
  - score_to_abc: header fields and body structure
  - Roundtrip score → ABC → parsed events (count, pitches, durations)
"""

import sys
import os
import tempfile

import pytest

# Allow running from repo root or backend/
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from midi_agent.abc_notation import (
    midi_note_to_abc,
    abc_to_midi_note,
    beats_to_abc_len,
    abc_len_to_beats,
    score_to_abc,
    parse_abc_to_events,
    abc_to_midi,
)


# ---------------------------------------------------------------------------
# midi_note_to_abc
# ---------------------------------------------------------------------------

class TestMidiNoteToAbc:
    def test_middle_c(self):
        assert midi_note_to_abc(60) == "c"

    def test_c4_is_lowercase(self):
        # C4 = MIDI 60
        assert midi_note_to_abc(60) == "c"

    def test_c3_is_uppercase(self):
        # C3 = MIDI 48
        assert midi_note_to_abc(48) == "C"

    def test_c5_has_apostrophe(self):
        # C5 = MIDI 72
        assert midi_note_to_abc(72) == "c'"

    def test_c6_has_two_apostrophes(self):
        # C6 = MIDI 84
        assert midi_note_to_abc(84) == "c''"

    def test_c2_has_comma(self):
        # C2 = MIDI 36
        assert midi_note_to_abc(36) == "C,"

    def test_a4(self):
        # A4 = MIDI 69
        assert midi_note_to_abc(69) == "a"

    def test_sharp_note(self):
        # C#4 = MIDI 61
        assert midi_note_to_abc(61) == "^c"

    def test_f_sharp_4(self):
        # F#4 = MIDI 66
        assert midi_note_to_abc(66) == "^f"

    def test_b4(self):
        # B4 = MIDI 71
        assert midi_note_to_abc(71) == "b"

    def test_e4(self):
        # E4 = MIDI 64
        assert midi_note_to_abc(64) == "e"

    def test_g5(self):
        # G5 = MIDI 79
        assert midi_note_to_abc(79) == "g'"

    def test_d3(self):
        # D3 = MIDI 50
        assert midi_note_to_abc(50) == "D"

    def test_a_sharp_4(self):
        # A#4 = MIDI 70
        assert midi_note_to_abc(70) == "^a"


# ---------------------------------------------------------------------------
# abc_to_midi_note
# ---------------------------------------------------------------------------

class TestAbcToMidiNote:
    def test_middle_c(self):
        assert abc_to_midi_note("c") == 60

    def test_c3(self):
        assert abc_to_midi_note("C") == 48

    def test_c5(self):
        assert abc_to_midi_note("c'") == 72

    def test_c2(self):
        assert abc_to_midi_note("C,") == 36

    def test_sharp_c4(self):
        assert abc_to_midi_note("^c") == 61

    def test_a4(self):
        assert abc_to_midi_note("a") == 69

    def test_b4(self):
        assert abc_to_midi_note("b") == 71

    def test_d3(self):
        assert abc_to_midi_note("D") == 50

    def test_f_sharp_4(self):
        assert abc_to_midi_note("^f") == 66

    def test_g5(self):
        assert abc_to_midi_note("g'") == 79


# ---------------------------------------------------------------------------
# Roundtrip: midi_note_to_abc / abc_to_midi_note
# ---------------------------------------------------------------------------

class TestPitchRoundtrip:
    @pytest.mark.parametrize("midi", [36, 48, 50, 60, 61, 64, 66, 69, 71, 72, 76, 79, 84])
    def test_roundtrip(self, midi):
        token = midi_note_to_abc(midi)
        assert abc_to_midi_note(token) == midi


# ---------------------------------------------------------------------------
# beats_to_abc_len / abc_len_to_beats
# ---------------------------------------------------------------------------

class TestLengthEncoding:
    DEFAULT = 0.25  # 1/16 note

    def test_one_sixteenth(self):
        assert beats_to_abc_len(0.25, self.DEFAULT) == ""

    def test_one_eighth(self):
        assert beats_to_abc_len(0.5, self.DEFAULT) == "2"

    def test_quarter_note(self):
        assert beats_to_abc_len(1.0, self.DEFAULT) == "4"

    def test_half_note(self):
        assert beats_to_abc_len(2.0, self.DEFAULT) == "8"

    def test_whole_note(self):
        assert beats_to_abc_len(4.0, self.DEFAULT) == "16"

    def test_three_sixteenths(self):
        assert beats_to_abc_len(0.75, self.DEFAULT) == "3"

    def test_abc_len_to_beats_empty(self):
        assert abc_len_to_beats("", self.DEFAULT) == pytest.approx(0.25)

    def test_abc_len_to_beats_4(self):
        assert abc_len_to_beats("4", self.DEFAULT) == pytest.approx(1.0)

    def test_abc_len_to_beats_8(self):
        assert abc_len_to_beats("8", self.DEFAULT) == pytest.approx(2.0)

    @pytest.mark.parametrize("beats", [0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0])
    def test_roundtrip(self, beats):
        length_str = beats_to_abc_len(beats, self.DEFAULT)
        result = abc_len_to_beats(length_str, self.DEFAULT)
        assert result == pytest.approx(beats)


# ---------------------------------------------------------------------------
# score_to_abc
# ---------------------------------------------------------------------------

SIMPLE_SCORE = {
    "title": "Test",
    "tempo_bpm": 120,
    "time_signature": {"beats": 4, "beat_type": 4},
    "ticks_per_beat": 480,
    "melody": [
        {"start_beat": 0.0, "duration_beats": 1.0, "midi_note": 60, "velocity": 80},
        {"start_beat": 1.0, "duration_beats": 0.5, "midi_note": 62, "velocity": 80},
        {"start_beat": 1.5, "duration_beats": 0.5, "midi_note": 64, "velocity": 80},
        {"start_beat": 2.0, "duration_beats": 2.0, "midi_note": 65, "velocity": 80},
    ],
}


class TestScoreToAbc:
    def test_header_x(self):
        abc = score_to_abc(SIMPLE_SCORE)
        assert "X:1" in abc

    def test_header_tempo(self):
        abc = score_to_abc(SIMPLE_SCORE)
        assert "Q:1/4=120" in abc

    def test_header_time_sig(self):
        abc = score_to_abc(SIMPLE_SCORE)
        assert "M:4/4" in abc

    def test_header_default_length(self):
        abc = score_to_abc(SIMPLE_SCORE)
        assert "L:1/16" in abc

    def test_header_key(self):
        abc = score_to_abc(SIMPLE_SCORE)
        assert "K:C" in abc

    def test_title(self):
        abc = score_to_abc(SIMPLE_SCORE)
        assert "T:Test" in abc

    def test_contains_middle_c(self):
        # midi 60 = 'c' with length 4 (quarter note = 4/16)
        abc = score_to_abc(SIMPLE_SCORE)
        assert "c4" in abc

    def test_contains_barline(self):
        # Need at least 2 measures to produce a barline
        two_measure_score = {
            **SIMPLE_SCORE,
            "melody": SIMPLE_SCORE["melody"] + [
                {"start_beat": 4.0, "duration_beats": 4.0, "midi_note": 67, "velocity": 80},
            ],
        }
        abc = score_to_abc(two_measure_score)
        assert "|" in abc

    def test_body_has_notes(self):
        abc = score_to_abc(SIMPLE_SCORE)
        lines = abc.strip().splitlines()
        # Last line is the body
        body = lines[-1]
        assert len(body) > 0
        assert "c" in body  # middle C

    def test_rest_filling(self):
        # Score with a gap at the beginning
        score_with_gap = {
            "title": "GapTest",
            "tempo_bpm": 120,
            "time_signature": {"beats": 4, "beat_type": 4},
            "ticks_per_beat": 480,
            "melody": [
                {"start_beat": 1.0, "duration_beats": 1.0, "midi_note": 60, "velocity": 80},
            ],
        }
        abc = score_to_abc(score_with_gap)
        # Should have a rest 'z4' for the first beat (4 sixteenth units)
        assert "z4" in abc

    def test_empty_melody(self):
        score = {
            "title": "Empty",
            "tempo_bpm": 120,
            "time_signature": {"beats": 4, "beat_type": 4},
            "ticks_per_beat": 480,
            "melody": [],
        }
        abc = score_to_abc(score)
        assert "X:1" in abc


# ---------------------------------------------------------------------------
# parse_abc_to_events
# ---------------------------------------------------------------------------

class TestParseAbcToEvents:
    def _make_abc(self):
        return score_to_abc(SIMPLE_SCORE)

    def test_tempo_parsed(self):
        abc = self._make_abc()
        parsed = parse_abc_to_events(abc)
        assert parsed["tempo_bpm"] == pytest.approx(120.0)

    def test_time_signature_parsed(self):
        abc = self._make_abc()
        parsed = parse_abc_to_events(abc)
        assert parsed["time_signature"]["beats"] == 4
        assert parsed["time_signature"]["beat_type"] == 4

    def test_note_count(self):
        abc = self._make_abc()
        parsed = parse_abc_to_events(abc)
        notes = [e for e in parsed["events"] if e["type"] == "note"]
        assert len(notes) == 4

    def test_first_note_pitch(self):
        abc = self._make_abc()
        parsed = parse_abc_to_events(abc)
        notes = [e for e in parsed["events"] if e["type"] == "note"]
        assert notes[0]["midi_note"] == 60  # middle C

    def test_first_note_duration(self):
        abc = self._make_abc()
        parsed = parse_abc_to_events(abc)
        notes = [e for e in parsed["events"] if e["type"] == "note"]
        # Quarter note = 4 sixteenth units
        assert notes[0]["dur_16ths"] == 4

    def test_note_order(self):
        abc = self._make_abc()
        parsed = parse_abc_to_events(abc)
        notes = [e for e in parsed["events"] if e["type"] == "note"]
        pitches = [n["midi_note"] for n in notes]
        assert pitches == [60, 62, 64, 65]

    def test_second_note_duration(self):
        abc = self._make_abc()
        parsed = parse_abc_to_events(abc)
        notes = [e for e in parsed["events"] if e["type"] == "note"]
        # 0.5 beats = 2 sixteenth units
        assert notes[1]["dur_16ths"] == 2


# ---------------------------------------------------------------------------
# Roundtrip: score → ABC → MIDI
# ---------------------------------------------------------------------------

class TestRoundtripToMidi:
    def test_midi_file_created(self, tmp_path):
        abc = score_to_abc(SIMPLE_SCORE)
        out = str(tmp_path / "test.mid")
        abc_to_midi(abc, out)
        assert os.path.exists(out)
        assert os.path.getsize(out) > 0

    def test_midi_note_count(self, tmp_path):
        """MIDI file should contain 4 note_on events (one per melody note)."""
        from mido import MidiFile

        abc = score_to_abc(SIMPLE_SCORE)
        out = str(tmp_path / "test.mid")
        abc_to_midi(abc, out)

        mid = MidiFile(out)
        note_ons = [
            msg for track in mid.tracks
            for msg in track
            if msg.type == "note_on" and msg.velocity > 0
        ]
        assert len(note_ons) == 4

    def test_midi_pitches(self, tmp_path):
        """MIDI note_on messages should have correct pitches."""
        from mido import MidiFile

        abc = score_to_abc(SIMPLE_SCORE)
        out = str(tmp_path / "test.mid")
        abc_to_midi(abc, out)

        mid = MidiFile(out)
        pitches = sorted(
            msg.note
            for track in mid.tracks
            for msg in track
            if msg.type == "note_on" and msg.velocity > 0
        )
        assert pitches == [60, 62, 64, 65]

    def test_midi_has_program_change(self, tmp_path):
        """MIDI file should start with program_change to piano (program=0)."""
        from mido import MidiFile

        abc = score_to_abc(SIMPLE_SCORE)
        out = str(tmp_path / "test.mid")
        abc_to_midi(abc, out)

        mid = MidiFile(out)
        prog_changes = [
            msg for track in mid.tracks
            for msg in track
            if msg.type == "program_change"
        ]
        assert len(prog_changes) >= 1
        assert prog_changes[0].program == 0

    def test_midi_has_tempo(self, tmp_path):
        """MIDI file should have a set_tempo meta message."""
        from mido import MidiFile, tempo2bpm

        abc = score_to_abc(SIMPLE_SCORE)
        out = str(tmp_path / "test.mid")
        abc_to_midi(abc, out)

        mid = MidiFile(out)
        tempo_msgs = [
            msg for track in mid.tracks
            for msg in track
            if msg.type == "set_tempo"
        ]
        assert len(tempo_msgs) >= 1
        assert tempo2bpm(tempo_msgs[0].tempo) == pytest.approx(120.0, abs=1.0)
