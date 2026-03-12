"""Tests for backend/abc_utils.py – ABC notation serialization utilities."""

import re
import pytest
import sys
import os

# Make sure the backend package is importable when running from the repo root.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from abc_utils import (
    midi_to_abc_pitch,
    abc_pitch_to_midi,
    to_abc,
    from_abc,
)


# ---------------------------------------------------------------------------
# midi_to_abc_pitch
# ---------------------------------------------------------------------------

class TestMidiToAbcPitch:
    def test_middle_c(self):
        assert midi_to_abc_pitch(60) == "C"

    def test_d4(self):
        assert midi_to_abc_pitch(62) == "D"

    def test_c5_lowercase(self):
        assert midi_to_abc_pitch(72) == "c"

    def test_c3_comma(self):
        assert midi_to_abc_pitch(48) == "C,"

    def test_c6_apostrophe(self):
        assert midi_to_abc_pitch(84) == "c'"

    def test_sharp_note(self):
        # C# / Db = MIDI 61 → ^C in ABC
        assert midi_to_abc_pitch(61) == "^C"

    def test_f_sharp_4(self):
        # F#4 = MIDI 66 → ^F
        assert midi_to_abc_pitch(66) == "^F"

    def test_b4(self):
        assert midi_to_abc_pitch(71) == "B"

    def test_c2(self):
        assert midi_to_abc_pitch(36) == "C,,"


# ---------------------------------------------------------------------------
# abc_pitch_to_midi
# ---------------------------------------------------------------------------

class TestAbcPitchToMidi:
    def test_middle_c(self):
        assert abc_pitch_to_midi("C") == 60

    def test_d4(self):
        assert abc_pitch_to_midi("D") == 62

    def test_c5_lowercase(self):
        assert abc_pitch_to_midi("c") == 72

    def test_c3_comma(self):
        assert abc_pitch_to_midi("C,") == 48

    def test_c6_apostrophe(self):
        assert abc_pitch_to_midi("c'") == 84

    def test_sharp_note(self):
        assert abc_pitch_to_midi("^C") == 61

    def test_rest_returns_zero(self):
        assert abc_pitch_to_midi("z") == 0

    def test_empty_returns_zero(self):
        assert abc_pitch_to_midi("") == 0

    def test_roundtrip_all_octaves(self):
        for midi in range(36, 96):
            abc = midi_to_abc_pitch(midi)
            assert abc_pitch_to_midi(abc) == midi, (
                f"Round-trip failed for MIDI {midi}: abc={abc!r}"
            )


# ---------------------------------------------------------------------------
# to_abc
# ---------------------------------------------------------------------------

MINIMAL_SCORE = {
    "version": "0.1",
    "title": "Test",
    "tempo_bpm": 120,
    "time_signature": {"beats": 4, "beat_type": 4},
    "ticks_per_beat": 480,
    "quantization": {"grid": "1/16", "swing": 0.0},
    "key_signature": {"fifths": 0, "mode": "major"},
    "melody": [
        {"start_beat": 0.0, "duration_beats": 1.0, "midi_note": 60, "velocity": 80},
        {"start_beat": 1.0, "duration_beats": 1.0, "midi_note": 62, "velocity": 80},
        {"start_beat": 2.0, "duration_beats": 1.0, "midi_note": 64, "velocity": 80},
        {"start_beat": 3.0, "duration_beats": 1.0, "midi_note": 65, "velocity": 80},
    ],
}


class TestToAbc:
    def test_required_headers_present(self):
        result = to_abc(MINIMAL_SCORE)
        for header in ("X:", "T:", "M:", "L:", "Q:", "K:"):
            assert header in result, f"Missing ABC header {header!r}"

    def test_x_header(self):
        assert "X:1" in to_abc(MINIMAL_SCORE)

    def test_title_header(self):
        assert "T:Test" in to_abc(MINIMAL_SCORE)

    def test_meter_header(self):
        assert "M:4/4" in to_abc(MINIMAL_SCORE)

    def test_default_length_header(self):
        assert "L:1/16" in to_abc(MINIMAL_SCORE)

    def test_tempo_header(self):
        assert "Q:1/4=120" in to_abc(MINIMAL_SCORE)

    def test_key_header(self):
        assert "K:C" in to_abc(MINIMAL_SCORE)

    def test_at_least_one_note_token(self):
        result = to_abc(MINIMAL_SCORE)
        # A note token is an (optional accidental) + letter + optional octave modifier
        note_pattern = re.compile(r"[_^=]?[A-Ga-g][,']?\d*")
        assert note_pattern.search(result), "No note tokens found in ABC output"

    def test_no_json_written(self):
        result = to_abc(MINIMAL_SCORE)
        # Should not contain JSON-like structure (curly braces with colons)
        assert "{" not in result and "}" not in result

    def test_output_is_string(self):
        assert isinstance(to_abc(MINIMAL_SCORE), str)

    def test_empty_melody_still_has_headers(self):
        score = dict(MINIMAL_SCORE, melody=[])
        result = to_abc(score)
        for header in ("X:", "T:", "M:", "L:", "Q:", "K:"):
            assert header in result

    def test_minor_key(self):
        score = dict(MINIMAL_SCORE,
                     key_signature={"fifths": -3, "mode": "minor"})
        assert "K:Ebm" in to_abc(score)

    def test_sharp_key(self):
        score = dict(MINIMAL_SCORE,
                     key_signature={"fifths": 2, "mode": "major"})
        assert "K:D" in to_abc(score)

    def test_bar_line_present(self):
        result = to_abc(MINIMAL_SCORE)
        assert "|" in result

    def test_note_c_present(self):
        result = to_abc(MINIMAL_SCORE)
        # MIDI 60 = C (middle C in octave 4)
        assert "C" in result


# ---------------------------------------------------------------------------
# from_abc  (round-trip)
# ---------------------------------------------------------------------------

class TestFromAbc:
    def test_roundtrip_tempo(self):
        abc = to_abc(MINIMAL_SCORE)
        score = from_abc(abc)
        assert score["tempo_bpm"] == 120

    def test_roundtrip_title(self):
        abc = to_abc(MINIMAL_SCORE)
        score = from_abc(abc)
        assert score["title"] == "Test"

    def test_roundtrip_time_signature(self):
        abc = to_abc(MINIMAL_SCORE)
        score = from_abc(abc)
        assert score["time_signature"]["beats"] == 4
        assert score["time_signature"]["beat_type"] == 4

    def test_roundtrip_key(self):
        abc = to_abc(MINIMAL_SCORE)
        score = from_abc(abc)
        assert score["key_signature"]["fifths"] == 0
        assert score["key_signature"]["mode"] == "major"

    def test_roundtrip_note_count(self):
        abc = to_abc(MINIMAL_SCORE)
        score = from_abc(abc)
        assert len(score["melody"]) == 4

    def test_roundtrip_midi_notes(self):
        abc = to_abc(MINIMAL_SCORE)
        score = from_abc(abc)
        midi_notes = [n["midi_note"] for n in score["melody"]]
        assert midi_notes == [60, 62, 64, 65]

    def test_roundtrip_returns_score_dict_keys(self):
        abc = to_abc(MINIMAL_SCORE)
        score = from_abc(abc)
        for key in ("version", "title", "tempo_bpm", "time_signature",
                    "ticks_per_beat", "key_signature", "melody"):
            assert key in score

    def test_from_abc_no_json_files(self, tmp_path):
        """Parsing ABC should never create a .json file on disk."""
        import os
        abc = to_abc(MINIMAL_SCORE)
        original_cwd = os.getcwd()
        try:
            os.chdir(tmp_path)
            from_abc(abc)
            json_files = list(tmp_path.glob("*.json"))
            assert json_files == [], f"Unexpected JSON files created: {json_files}"
        finally:
            os.chdir(original_cwd)


# ---------------------------------------------------------------------------
# Integration: to_abc output file validation
# ---------------------------------------------------------------------------

class TestAbcOutputFile:
    def test_write_abc_file_not_json(self, tmp_path):
        """to_abc output written to analysis.abc should not be JSON."""
        abc_path = tmp_path / "analysis.abc"
        content = to_abc(MINIMAL_SCORE)
        abc_path.write_text(content)

        assert abc_path.exists()
        assert not (tmp_path / "analysis.json").exists()
        text = abc_path.read_text()
        assert "X:1" in text
        assert "K:" in text

    def test_abc_file_has_note_tokens(self, tmp_path):
        abc_path = tmp_path / "analysis.abc"
        abc_path.write_text(to_abc(MINIMAL_SCORE))
        text = abc_path.read_text()
        note_pattern = re.compile(r"[_^=]?[A-Ga-g][,']?\d*")
        assert note_pattern.search(text)
