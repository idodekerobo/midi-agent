import numpy as np
import librosa
import os

AUDIO_PATH = "uploaded_audio.mp3"
OUT_PATH = "analysis.abc"

QUANTIZE_GRID = 0.25  # 1/16th note in beats

# ---------------------------------------------------------------------------
# ABC notation helpers
# ---------------------------------------------------------------------------

_PITCH_CLASS_TO_ABC = {
    0:  ("C", ""),  1:  ("C", "^"),  2:  ("D", ""),  3:  ("D", "^"),
    4:  ("E", ""),  5:  ("F", ""),   6:  ("F", "^"), 7:  ("G", ""),
    8:  ("G", "^"), 9:  ("A", ""),  10: ("A", "^"), 11: ("B", ""),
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
        s = float(n["start_beat"])
        d = float(n["duration_beats"])
        m = int(n["midi_note"])
        if s > cursor + 0.001:
            raw.append(("z", s - cursor))
        raw.append((midi_to_abc_pitch(m) if m > 0 else "z", d))
        cursor = s + d
    # Split events at measure boundaries
    flat, pos = [], 0.0
    for pitch, dur in raw:
        rem = dur
        while rem > 0.001:
            midx = int(pos / measure_len)
            mend = (midx + 1) * measure_len
            chunk = min(rem, mend - pos)
            flat.append((pitch, chunk))
            pos += chunk
            rem -= chunk
    # Group into measures
    measures, cur_m, cur_tot = [], [], 0.0
    for pitch, dur in flat:
        cur_m.append((pitch, dur))
        cur_tot += dur
        if abs(cur_tot - measure_len) < 0.001:
            measures.append(cur_m)
            cur_m, cur_tot = [], 0.0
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
        body.append(" | ".join(render(m) for m in measures[i:i + 4]) + " |")
    lines += body
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Melody extraction helpers
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    if not os.path.exists(AUDIO_PATH):
        print(f"File not found: {AUDIO_PATH}")
        return

    y, sr = librosa.load(AUDIO_PATH, sr=22050, mono=True, duration=120)
    duration = float(librosa.get_duration(y=y, sr=sr))

    # Tempo and beat tracking
    tempo, beats = librosa.beat.beat_track(y=y, sr=sr)
    bpm = float(tempo)
    if bpm <= 0:
        bpm = 120.0

    # Onset detection
    onset_frames = librosa.onset.onset_detect(y=y, sr=sr, backtrack=False)
    onset_times  = librosa.frames_to_time(onset_frames, sr=sr).tolist()

    # Pitch tracking (pyin)
    f0, voiced_flag, _ = librosa.pyin(
        y,
        fmin=librosa.note_to_hz("C2"),
        fmax=librosa.note_to_hz("C7"),
        sr=sr,
    )
    midi_float  = np.nan_to_num(librosa.hz_to_midi(f0), nan=0.0)
    voiced_flag = voiced_flag.astype(bool)

    # Loudness (RMS)
    rms = librosa.feature.rms(y=y)[0]

    # Build melody from onset-bounded segments
    boundaries = sorted(set([0.0] + onset_times + [duration]))
    raw_notes = []
    for i in range(len(boundaries) - 1):
        t0, t1 = boundaries[i], boundaries[i + 1]
        if t1 - t0 < 0.05:
            continue
        midi_note, voiced = get_pitch_for_segment(t0, t1, midi_float, voiced_flag, duration)
        if not voiced or midi_note <= 0:
            continue
        velocity = get_velocity(t0, t1, rms, duration)
        start_b  = quantize(t0 * (bpm / 60.0), QUANTIZE_GRID)
        dur_b    = quantize((t1 - t0) * (bpm / 60.0), QUANTIZE_GRID) or QUANTIZE_GRID
        raw_notes.append({
            "start_beat": start_b, "duration_beats": dur_b,
            "midi_note": midi_note, "velocity": velocity,
        })

    # Resolve overlaps (monophonic enforcement)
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
                    melody.append({
                        "start_beat": round(s, 4), "duration_beats": round(split_d, 4),
                        "midi_note": m, "velocity": v,
                    })
                d -= split_d
                s = m_end
                if d <= 0:
                    break
            else:
                melody.append({
                    "start_beat": round(s, 4), "duration_beats": round(d, 4),
                    "midi_note": m, "velocity": v,
                })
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
