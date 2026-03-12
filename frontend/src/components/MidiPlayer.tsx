"use client";

import { useState, useRef, useCallback, useEffect } from "react";
import { Play, Pause, Square, Download } from "lucide-react";
import { Midi } from "@tonejs/midi";

interface MidiPlayerProps {
  midiBlob: Blob | null;
  filename?: string;
}

type PlayState = "idle" | "playing" | "paused" | "stopped";

interface ScheduledNote {
  oscillator: OscillatorNode;
  gainNode: GainNode;
}

/** Convert MIDI note number to frequency in Hz */
function midiToFreq(note: number): number {
  return 440 * Math.pow(2, (note - 69) / 12);
}

export function MidiPlayer({ midiBlob, filename = "output.mid" }: MidiPlayerProps) {
  const [playState, setPlayState] = useState<PlayState>("idle");
  const [progress, setProgress] = useState(0);
  const [duration, setDuration] = useState(0);
  const [parseError, setParseError] = useState<string | null>(null);

  const audioCtxRef = useRef<AudioContext | null>(null);
  const scheduledRef = useRef<ScheduledNote[]>([]);
  const startTimeRef = useRef<number>(0);
  const pausedAtRef = useRef<number>(0);
  const animFrameRef = useRef<number>(0);
  const midiDataRef = useRef<Midi | null>(null);

  // Parse MIDI whenever blob changes
  useEffect(() => {
    if (!midiBlob) {
      midiDataRef.current = null;
      setDuration(0);
      setProgress(0);
      setPlayState("idle");
      setParseError(null);
      return;
    }
    const reader = new FileReader();
    reader.onload = (e) => {
      try {
        const buffer = e.target?.result as ArrayBuffer;
        const midi = new Midi(buffer);
        midiDataRef.current = midi;
        setDuration(midi.duration);
        setParseError(null);
      } catch (err) {
        setParseError("Failed to parse MIDI file.");
        console.error(err);
      }
    };
    reader.readAsArrayBuffer(midiBlob);
  }, [midiBlob]);

  const stopAll = useCallback(() => {
    cancelAnimationFrame(animFrameRef.current);
    for (const { oscillator, gainNode } of scheduledRef.current) {
      try {
        gainNode.gain.cancelScheduledValues(0);
        gainNode.gain.setValueAtTime(0, 0);
        oscillator.stop();
        oscillator.disconnect();
        gainNode.disconnect();
      } catch {
        // already stopped
      }
    }
    scheduledRef.current = [];
  }, []);

  const schedulePlayback = useCallback(
    (offsetSeconds: number) => {
      const midi = midiDataRef.current;
      if (!midi) return;

      const ctx = audioCtxRef.current!;
      const now = ctx.currentTime;
      startTimeRef.current = now - offsetSeconds;

      const masterGain = ctx.createGain();
      masterGain.gain.value = 0.3;
      masterGain.connect(ctx.destination);

      for (const track of midi.tracks) {
        for (const note of track.notes) {
          const noteStart = note.time - offsetSeconds;
          if (noteStart + note.duration < 0) continue; // already passed

          const osc = ctx.createOscillator();
          const gainNode = ctx.createGain();

          osc.type = "triangle";
          osc.frequency.value = midiToFreq(note.midi);

          gainNode.gain.setValueAtTime(0, now);
          const attackEnd = now + Math.max(noteStart, 0) + 0.02;
          const sustainStart = attackEnd + 0.01;
          const releaseStart = now + Math.max(noteStart, 0) + note.duration - 0.05;
          const releaseEnd = releaseStart + 0.05;

          gainNode.gain.linearRampToValueAtTime(note.velocity, attackEnd);
          gainNode.gain.linearRampToValueAtTime(note.velocity * 0.7, sustainStart);
          gainNode.gain.setValueAtTime(note.velocity * 0.7, Math.max(releaseStart, sustainStart));
          gainNode.gain.linearRampToValueAtTime(0, releaseEnd);

          osc.connect(gainNode);
          gainNode.connect(masterGain);

          const startAt = now + Math.max(noteStart, 0.001);
          const stopAt = now + Math.max(noteStart, 0) + note.duration;
          osc.start(startAt);
          osc.stop(Math.max(stopAt, startAt + 0.05));

          scheduledRef.current.push({ oscillator: osc, gainNode });
        }
      }
    },
    []
  );

  const updateProgress = useCallback(() => {
    if (!audioCtxRef.current) return;
    const elapsed = audioCtxRef.current.currentTime - startTimeRef.current;
    setProgress(Math.min(elapsed, duration));
    if (elapsed < duration) {
      animFrameRef.current = requestAnimationFrame(updateProgress);
    } else {
      setPlayState("stopped");
      setProgress(duration);
    }
  }, [duration]);

  const handlePlay = useCallback(async () => {
    if (!midiDataRef.current) return;

    if (!audioCtxRef.current || audioCtxRef.current.state === "closed") {
      audioCtxRef.current = new AudioContext();
    }
    if (audioCtxRef.current.state === "suspended") {
      await audioCtxRef.current.resume();
    }

    stopAll();

    const offset = playState === "paused" ? pausedAtRef.current : 0;
    if (playState !== "paused") setProgress(0);

    schedulePlayback(offset);
    setPlayState("playing");
    animFrameRef.current = requestAnimationFrame(updateProgress);
  }, [playState, schedulePlayback, stopAll, updateProgress]);

  const handlePause = useCallback(() => {
    if (!audioCtxRef.current) return;
    pausedAtRef.current = audioCtxRef.current.currentTime - startTimeRef.current;
    stopAll();
    audioCtxRef.current.suspend();
    setPlayState("paused");
    cancelAnimationFrame(animFrameRef.current);
  }, [stopAll]);

  const handleStop = useCallback(() => {
    stopAll();
    if (audioCtxRef.current) {
      audioCtxRef.current.suspend();
    }
    pausedAtRef.current = 0;
    setProgress(0);
    setPlayState("stopped");
    cancelAnimationFrame(animFrameRef.current);
  }, [stopAll]);

  const handleDownload = useCallback(() => {
    if (!midiBlob) return;
    const url = URL.createObjectURL(midiBlob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  }, [midiBlob, filename]);

  const formatTime = (s: number) => {
    const m = Math.floor(s / 60);
    const sec = Math.floor(s % 60);
    return `${m}:${sec.toString().padStart(2, "0")}`;
  };

  if (!midiBlob) {
    return (
      <div className="p-4 bg-gray-800 rounded text-sm text-gray-500 text-center">
        No MIDI loaded yet.
      </div>
    );
  }

  if (parseError) {
    return (
      <div className="p-4 bg-red-900/30 rounded text-sm text-red-400">
        {parseError}
      </div>
    );
  }

  const progressPct = duration > 0 ? (progress / duration) * 100 : 0;

  return (
    <div className="space-y-3">
      {/* Progress bar */}
      <div className="space-y-1">
        <div className="w-full h-2 bg-gray-700 rounded-full overflow-hidden">
          <div
            className="h-full bg-blue-500 transition-all"
            style={{ width: `${progressPct}%` }}
          />
        </div>
        <div className="flex justify-between text-[10px] text-gray-500 font-mono">
          <span>{formatTime(progress)}</span>
          <span>{formatTime(duration)}</span>
        </div>
      </div>

      {/* Controls */}
      <div className="flex items-center gap-2">
        {playState === "playing" ? (
          <button
            onClick={handlePause}
            className="flex items-center gap-1 px-3 py-1.5 bg-blue-600 hover:bg-blue-500 text-white text-xs rounded transition-colors"
          >
            <Pause size={12} />
            Pause
          </button>
        ) : (
          <button
            onClick={handlePlay}
            className="flex items-center gap-1 px-3 py-1.5 bg-blue-600 hover:bg-blue-500 text-white text-xs rounded transition-colors"
          >
            <Play size={12} />
            {playState === "paused" ? "Resume" : "Play"}
          </button>
        )}
        <button
          onClick={handleStop}
          disabled={playState === "idle" || playState === "stopped"}
          className="flex items-center gap-1 px-3 py-1.5 bg-gray-700 hover:bg-gray-600 text-white text-xs rounded transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
        >
          <Square size={12} />
          Stop
        </button>
        <button
          onClick={handleDownload}
          className="flex items-center gap-1 px-3 py-1.5 bg-gray-700 hover:bg-gray-600 text-white text-xs rounded transition-colors ml-auto"
        >
          <Download size={12} />
          Download MIDI
        </button>
      </div>

      <p className="text-[10px] text-gray-500">
        Playback uses a simple triangle-wave synth via Web Audio API.
        For best sound quality, download and play in a DAW or media player.
      </p>
    </div>
  );
}
