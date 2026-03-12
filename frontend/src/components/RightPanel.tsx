"use client";

import { CheckCircle, XCircle, Clock } from "lucide-react";
import { MidiPlayer } from "./MidiPlayer";

export type RenderStatus = "idle" | "running" | "success" | "error";

interface RightPanelProps {
  renderStatus: RenderStatus;
  renderMessage?: string;
  midiBlob: Blob | null;
  midiFilename?: string;
}

export function RightPanel({
  renderStatus,
  renderMessage,
  midiBlob,
  midiFilename = "output.mid",
}: RightPanelProps) {
  return (
    <div className="flex flex-col gap-4 p-4 h-full overflow-y-auto">
      <h2 className="text-sm font-semibold text-gray-200">Output</h2>

      {/* Render status */}
      <div className="space-y-2">
        <p className="text-xs text-gray-400 font-medium">Render Status</p>
        <div
          className={`flex items-center gap-2 p-3 rounded text-sm ${
            renderStatus === "idle"
              ? "bg-gray-800 text-gray-500"
              : renderStatus === "running"
              ? "bg-blue-900/40 text-blue-300"
              : renderStatus === "success"
              ? "bg-green-900/40 text-green-300"
              : "bg-red-900/40 text-red-300"
          }`}
        >
          {renderStatus === "idle" && <Clock size={14} className="shrink-0" />}
          {renderStatus === "running" && (
            <span className="animate-spin inline-block w-3 h-3 border-2 border-current border-t-transparent rounded-full shrink-0" />
          )}
          {renderStatus === "success" && (
            <CheckCircle size={14} className="shrink-0" />
          )}
          {renderStatus === "error" && (
            <XCircle size={14} className="shrink-0" />
          )}
          <span>
            {renderStatus === "idle" && "Idle — click Render MIDI to start"}
            {renderStatus === "running" && "Rendering MIDI…"}
            {renderStatus === "success" &&
              (renderMessage || "MIDI rendered successfully!")}
            {renderStatus === "error" &&
              (renderMessage || "Render failed. Check CLI output.")}
          </span>
        </div>
      </div>

      <hr className="border-gray-700" />

      {/* MIDI Playback */}
      <div className="space-y-2">
        <p className="text-xs text-gray-400 font-medium">MIDI Playback</p>
        <MidiPlayer midiBlob={midiBlob} filename={midiFilename} />
      </div>

      {/* Help text */}
      {!midiBlob && (
        <div className="mt-auto text-[10px] text-gray-600 space-y-1">
          <p>Workflow:</p>
          <ol className="list-decimal list-inside space-y-0.5 text-gray-500">
            <li>Load an audio or ABC file (left panel)</li>
            <li>Edit the ABC in the center editor</li>
            <li>Click <span className="text-gray-400">Render MIDI</span></li>
            <li>Play or download the result here</li>
          </ol>
        </div>
      )}
    </div>
  );
}
