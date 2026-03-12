"use client";

import { useRef, useState } from "react";
import { Music, FileAudio, FileText, ChevronRight, Clipboard } from "lucide-react";

interface LeftPanelProps {
  abcContent: string;
  onABCChange: (abc: string) => void;
  onMidiReady: (blob: Blob, filename: string) => void;
  isBackendAvailable: boolean;
}

type AnalyzeState = "idle" | "running" | "done" | "error";
type RenderState = "idle" | "running" | "done" | "error";

export function LeftPanel({
  abcContent,
  onABCChange,
  onMidiReady,
  isBackendAvailable,
}: LeftPanelProps) {
  const audioInputRef = useRef<HTMLInputElement>(null);
  const abcInputRef = useRef<HTMLInputElement>(null);
  const midiInputRef = useRef<HTMLInputElement>(null);

  const [audioFile, setAudioFile] = useState<File | null>(null);
  const [analyzeState, setAnalyzeState] = useState<AnalyzeState>("idle");
  const [analyzeError, setAnalyzeError] = useState<string | null>(null);
  const [renderState, setRenderState] = useState<RenderState>("idle");
  const [renderError, setRenderError] = useState<string | null>(null);
  const [pasteABC, setPasteABC] = useState("");
  const [showPasteArea, setShowPasteArea] = useState(false);
  const [showMidiUpload, setShowMidiUpload] = useState(false);

  const handleAudioSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) setAudioFile(file);
  };

  const handleABCFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (ev) => {
      const text = ev.target?.result as string;
      onABCChange(text);
    };
    reader.readAsText(file);
  };

  const handleMidiFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    onMidiReady(file, file.name);
    setShowMidiUpload(false);
    setRenderState("done");
  };

  const handleAnalyzeToABC = async () => {
    if (!audioFile) return;

    if (isBackendAvailable) {
      // Real mode: call /chat endpoint
      setAnalyzeState("running");
      setAnalyzeError(null);
      try {
        const formData = new FormData();
        formData.append(
          "message",
          "Please analyze this audio file and output an ABC notation file (analysis.abc). " +
            "Return the complete ABC notation in your response."
        );
        formData.append("history_json", "[]");
        formData.append("file", audioFile);

        const response = await fetch("http://localhost:8000/chat", {
          method: "POST",
          body: formData,
        });

        if (!response.ok) throw new Error(response.statusText);

        const reader = response.body!.getReader();
        const decoder = new TextDecoder();
        let abcResult = "";

        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          const chunk = decoder.decode(value);
          for (const line of chunk.split("\n\n")) {
            if (line.startsWith("data: ")) {
              try {
                const data = JSON.parse(line.replace("data: ", ""));
                if (data.type === "final" && data.content) {
                  abcResult = data.content;
                }
              } catch {}
            }
          }
        }

        if (abcResult) {
          // Try to extract ABC block from response
          const abcMatch = abcResult.match(/X:\d+[\s\S]+?(?=\n\n|\n$|$)/);
          if (abcMatch) {
            onABCChange(abcMatch[0]);
          } else {
            onABCChange(abcResult);
          }
          setAnalyzeState("done");
        } else {
          throw new Error("No ABC content in response");
        }
      } catch (err: unknown) {
        const msg = err instanceof Error ? err.message : "Unknown error";
        setAnalyzeError(msg);
        setAnalyzeState("error");
      }
    } else {
      // Mock mode: show CLI instructions
      setAnalyzeState("done");
      setShowPasteArea(true);
    }
  };

  const handleRenderMidi = async () => {
    if (!abcContent.trim()) return;

    if (isBackendAvailable) {
      setRenderState("running");
      setRenderError(null);
      try {
        const formData = new FormData();
        formData.append(
          "message",
          `Please convert this ABC notation to a MIDI file (output.mid) and return the MIDI file data:\n\n${abcContent}`
        );
        formData.append("history_json", "[]");

        const response = await fetch("http://localhost:8000/chat", {
          method: "POST",
          body: formData,
        });

        if (!response.ok) throw new Error(response.statusText);
        // Backend streams text; we show mock upload as fallback
        setRenderState("done");
        setShowMidiUpload(true);
      } catch (err: unknown) {
        const msg = err instanceof Error ? err.message : "Unknown error";
        setRenderError(msg);
        setRenderState("error");
      }
    } else {
      // Mock mode
      setRenderState("done");
      setShowMidiUpload(true);
    }
  };

  const audioFilename = audioFile?.name ?? null;
  const cliAnalyzeCmd = audioFilename
    ? `cd /path/to/repo/backend && python -c "
import sys; sys.path.insert(0, '.')
from skills.create_midi.SKILL import run_pipeline
run_pipeline('${audioFilename}')
"`
    : `# 1. Place your audio file in the backend directory
# 2. Run:
cd /path/to/repo/backend
uv run python -c "
import librosa
import json
y, sr = librosa.load('your_audio.mp3')
# see backend/skills/create_midi/SKILL.md for full pipeline
"`;

  const cliRenderCmd = `# Save your ABC to a file, then run:
cd /path/to/repo/backend

# Option A – use abc2midi (install with: apt install abcmidi)
abc2midi score.abc -o output.mid

# Option B – use the agent backend (requires .env with GEMINI_API_KEY)
uv run uvicorn main:app --reload
# then use the chat interface at http://localhost:3000`;

  return (
    <div className="flex flex-col gap-4 p-4 h-full overflow-y-auto">
      <h2 className="text-sm font-semibold text-gray-200">Inputs</h2>

      {/* Audio file picker */}
      <div className="space-y-2">
        <label className="block text-xs text-gray-400 font-medium">
          Audio File (.mp3 / .wav)
        </label>
        <div
          className="border border-dashed border-gray-600 rounded p-3 cursor-pointer hover:border-gray-400 transition-colors text-center"
          onClick={() => audioInputRef.current?.click()}
        >
          <FileAudio size={20} className="mx-auto text-gray-500 mb-1" />
          {audioFile ? (
            <p className="text-xs text-blue-400 truncate">{audioFile.name}</p>
          ) : (
            <p className="text-xs text-gray-500">Click to select audio file</p>
          )}
        </div>
        <input
          ref={audioInputRef}
          type="file"
          accept=".mp3,.wav,audio/*"
          className="hidden"
          onChange={handleAudioSelect}
        />
      </div>

      {/* ABC file picker */}
      <div className="space-y-2">
        <label className="block text-xs text-gray-400 font-medium">
          ABC File (.abc / .txt)
        </label>
        <div
          className="border border-dashed border-gray-600 rounded p-3 cursor-pointer hover:border-gray-400 transition-colors text-center"
          onClick={() => abcInputRef.current?.click()}
        >
          <FileText size={20} className="mx-auto text-gray-500 mb-1" />
          <p className="text-xs text-gray-500">Click to load existing ABC file</p>
        </div>
        <input
          ref={abcInputRef}
          type="file"
          accept=".abc,.txt,text/*"
          className="hidden"
          onChange={handleABCFileSelect}
        />
      </div>

      <hr className="border-gray-700" />

      {/* Analyze button */}
      <div className="space-y-2">
        <button
          onClick={handleAnalyzeToABC}
          disabled={!audioFile || analyzeState === "running"}
          className="w-full flex items-center justify-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40 disabled:cursor-not-allowed text-white text-sm rounded transition-colors"
        >
          {analyzeState === "running" ? (
            <>
              <span className="animate-spin inline-block w-3 h-3 border-2 border-white border-t-transparent rounded-full" />
              Analyzing…
            </>
          ) : (
            <>
              <Music size={14} />
              Analyze to ABC
            </>
          )}
        </button>

        {!audioFile && (
          <p className="text-[10px] text-gray-500 text-center">
            Select an audio file first
          </p>
        )}

        {!isBackendAvailable && audioFile && analyzeState !== "running" && (
          <div className="space-y-2">
            <p className="text-[10px] text-yellow-400">
              ⚠ Backend not detected — mock mode. Run this CLI command, then paste the ABC output below:
            </p>
            <div className="relative">
              <pre className="text-[10px] bg-gray-900 text-gray-300 p-2 rounded overflow-x-auto font-mono whitespace-pre-wrap break-all">
                {cliAnalyzeCmd}
              </pre>
              <button
                onClick={() => navigator.clipboard.writeText(cliAnalyzeCmd)}
                className="absolute top-1 right-1 p-1 text-gray-500 hover:text-gray-200"
                title="Copy command"
              >
                <Clipboard size={12} />
              </button>
            </div>
          </div>
        )}

        {analyzeState === "error" && (
          <p className="text-[10px] text-red-400">Error: {analyzeError}</p>
        )}

        {/* Paste ABC area */}
        {showPasteArea && (
          <div className="space-y-1">
            <label className="text-[10px] text-gray-400">Paste ABC output here:</label>
            <textarea
              className="w-full h-24 text-xs font-mono bg-gray-900 text-gray-200 border border-gray-600 rounded p-2 resize-none focus:outline-none focus:border-blue-500"
              value={pasteABC}
              onChange={(e) => setPasteABC(e.target.value)}
              placeholder="Paste your ABC notation here…"
            />
            <button
              onClick={() => {
                if (pasteABC.trim()) {
                  onABCChange(pasteABC.trim());
                  setShowPasteArea(false);
                  setPasteABC("");
                }
              }}
              disabled={!pasteABC.trim()}
              className="w-full flex items-center justify-center gap-1 px-2 py-1.5 bg-blue-700 hover:bg-blue-600 disabled:opacity-40 text-white text-xs rounded"
            >
              <ChevronRight size={12} />
              Load into Editor
            </button>
          </div>
        )}
      </div>

      {/* Render MIDI button */}
      <div className="space-y-2">
        <button
          onClick={handleRenderMidi}
          disabled={!abcContent.trim() || renderState === "running"}
          className="w-full flex items-center justify-center gap-2 px-4 py-2 bg-emerald-600 hover:bg-emerald-500 disabled:opacity-40 disabled:cursor-not-allowed text-white text-sm rounded transition-colors"
        >
          {renderState === "running" ? (
            <>
              <span className="animate-spin inline-block w-3 h-3 border-2 border-white border-t-transparent rounded-full" />
              Rendering…
            </>
          ) : (
            <>
              <Music size={14} />
              Render MIDI
            </>
          )}
        </button>

        {!abcContent.trim() && (
          <p className="text-[10px] text-gray-500 text-center">
            Add ABC notation in the editor first
          </p>
        )}

        {!isBackendAvailable && abcContent.trim() && renderState !== "running" && (
          <div className="space-y-2">
            <p className="text-[10px] text-yellow-400">
              ⚠ Mock mode — run one of these commands, then upload the .mid file:
            </p>
            <div className="relative">
              <pre className="text-[10px] bg-gray-900 text-gray-300 p-2 rounded overflow-x-auto font-mono whitespace-pre-wrap break-all">
                {cliRenderCmd}
              </pre>
              <button
                onClick={() => navigator.clipboard.writeText(cliRenderCmd)}
                className="absolute top-1 right-1 p-1 text-gray-500 hover:text-gray-200"
                title="Copy command"
              >
                <Clipboard size={12} />
              </button>
            </div>
          </div>
        )}

        {renderState === "error" && (
          <p className="text-[10px] text-red-400">Error: {renderError}</p>
        )}

        {/* MIDI upload */}
        {showMidiUpload && (
          <div className="space-y-1">
            <label className="text-[10px] text-gray-400">
              Upload the generated .mid file:
            </label>
            <div
              className="border border-dashed border-gray-600 rounded p-3 cursor-pointer hover:border-gray-400 transition-colors text-center"
              onClick={() => midiInputRef.current?.click()}
            >
              <Music size={16} className="mx-auto text-gray-500 mb-1" />
              <p className="text-xs text-gray-500">Click to upload .mid file</p>
            </div>
            <input
              ref={midiInputRef}
              type="file"
              accept=".mid,.midi,audio/midi,audio/x-midi"
              className="hidden"
              onChange={handleMidiFileUpload}
            />
          </div>
        )}
      </div>

      {/* Mode indicator */}
      <div className="mt-auto pt-2 border-t border-gray-700">
        <span
          className={`text-[10px] px-2 py-0.5 rounded-full font-mono ${
            isBackendAvailable
              ? "bg-green-900 text-green-300"
              : "bg-yellow-900 text-yellow-300"
          }`}
        >
          {isBackendAvailable ? "● API Mode" : "● Mock Mode"}
        </span>
      </div>
    </div>
  );
}
