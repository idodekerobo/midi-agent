"""
create_abc.py – Convert analysis.json → score.abc

This replaces create_score.py + render_musicxml.py in the pipeline.
ABC notation is the canonical intermediate representation:

    analyze_audio.py → analysis.json → create_abc.py → score.abc
                                                           ↓
                                                    abc_to_midi.py → output.mid

Usage:
    python create_abc.py
"""

import json
import sys
import os
import math
import numpy as np

# Allow running from example_output_v3/ directory directly, or via the agent
# workspace where backend is on the path.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from midi_agent.abc_notation import score_to_abc

ANALYSIS_PATH = "analysis.json"
OUT_PATH = "score.abc"

TICKS_PER_BEAT = 480
QUANTIZE_GRID = 0.25  # 1/16th note in beat units


def quantize(value: float, grid: float) -> float:
    return round(value / grid) * grid


def get_pitch_stats(start_time, end_time, analysis):
    n_frames = len(analysis["pyin_midi_float"])
    duration = analysis["duration_seconds"]
    if duration == 0:
        return 0, False

    start_idx = int((start_time / duration) * n_frames)
    end_idx = int((end_time / duration) * n_frames)
    start_idx = max(0, start_idx)
    end_idx = min(n_frames, end_idx)

    if start_idx >= end_idx:
        return 0, False

    segment_pitches = analysis["pyin_midi_float"][start_idx:end_idx]
    segment_voiced = analysis["pyin_voiced_flag"][start_idx:end_idx]
    voiced_pitches = [p for p, v in zip(segment_pitches, segment_voiced) if v]

    if not voiced_pitches:
        return 0, False

    return int(round(float(np.median(voiced_pitches)))), True


def get_velocity(start_time, end_time, analysis):
    n_frames = len(analysis["rms"])
    duration = analysis["duration_seconds"]
    if duration == 0:
        return 80

    start_idx = max(0, int((start_time / duration) * n_frames))
    end_idx = min(n_frames, int((end_time / duration) * n_frames))

    if start_idx >= end_idx:
        return 80

    avg_rms = float(np.mean(analysis["rms"][start_idx:end_idx]))
    return int(min(127, max(40, avg_rms * 400)))


def main():
    with open(ANALYSIS_PATH, "r") as f:
        analysis = json.load(f)

    bpm = float(analysis["tempo_bpm"])
    if bpm <= 0:
        bpm = 120.0

    onsets = analysis["onset_times_seconds"]
    duration = analysis["duration_seconds"]

    boundaries = sorted(set([0.0] + list(onsets) + [duration]))

    notes = []
    for i in range(len(boundaries) - 1):
        start_t = boundaries[i]
        end_t = boundaries[i + 1]

        if end_t - start_t < 0.05:
            continue

        midi_note, voiced = get_pitch_stats(start_t, end_t, analysis)

        if voiced and midi_note > 0:
            velocity = get_velocity(start_t, end_t, analysis)

            start_beat = start_t * (bpm / 60.0)
            dur_beats = (end_t - start_t) * (bpm / 60.0)

            q_start = quantize(start_beat, QUANTIZE_GRID)
            q_dur = quantize(dur_beats, QUANTIZE_GRID)

            if q_dur == 0:
                q_dur = QUANTIZE_GRID

            notes.append(
                {
                    "start_beat": q_start,
                    "duration_beats": q_dur,
                    "midi_note": midi_note,
                    "velocity": velocity,
                }
            )

    # Resolve overlaps
    notes.sort(key=lambda x: x["start_beat"])
    clean_notes = []
    if notes:
        current = notes[0]
        for next_note in notes[1:]:
            if current["start_beat"] + current["duration_beats"] > next_note["start_beat"]:
                new_dur = next_note["start_beat"] - current["start_beat"]
                current["duration_beats"] = max(QUANTIZE_GRID, new_dur)
            if current["duration_beats"] > 0:
                clean_notes.append(current)
            current = next_note
        clean_notes.append(current)

    # Split notes at measure boundaries (measure = 4 beats)
    final_melody = []
    for note in clean_notes:
        start = note["start_beat"]
        dur = note["duration_beats"]
        note_val = note["midi_note"]
        vel = note["velocity"]

        while True:
            measure_idx = int(start // 4)
            measure_end = (measure_idx + 1) * 4
            if start + dur > measure_end:
                split_dur = measure_end - start
                if split_dur > 0:
                    final_melody.append(
                        {
                            "start_beat": round(start, 4),
                            "duration_beats": round(split_dur, 4),
                            "midi_note": note_val,
                            "velocity": vel,
                        }
                    )
                dur -= split_dur
                start = measure_end
                if dur <= 0:
                    break
            else:
                final_melody.append(
                    {
                        "start_beat": round(start, 4),
                        "duration_beats": round(dur, 4),
                        "midi_note": note_val,
                        "velocity": vel,
                    }
                )
                break

    score = {
        "title": "Transcription",
        "tempo_bpm": round(bpm),
        "time_signature": {"beats": 4, "beat_type": 4},
        "ticks_per_beat": TICKS_PER_BEAT,
        "melody": final_melody,
    }

    abc_str = score_to_abc(score)

    with open(OUT_PATH, "w") as f:
        f.write(abc_str)
        f.write("\n")

    print(f"Wrote {OUT_PATH}")
    print(f"  Tempo: {round(bpm)} BPM, {len(final_melody)} notes")


if __name__ == "__main__":
    main()
