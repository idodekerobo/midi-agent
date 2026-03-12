"use client";

import { useState, useEffect, useMemo } from "react";
import { LeftPanel } from "@/components/LeftPanel";
import { ABCEditor } from "@/components/ABCEditor";
import { ABCValidator } from "@/components/ABCValidator";
import { RightPanel, type RenderStatus } from "@/components/RightPanel";
import { validateABC, ABC_STARTER_TEMPLATE } from "@/lib/abcValidation";
import { Music2 } from "lucide-react";

export default function Home() {
  const [abcContent, setAbcContent] = useState(ABC_STARTER_TEMPLATE);
  const [midiBlob, setMidiBlob] = useState<Blob | null>(null);
  const [midiFilename, setMidiFilename] = useState("output.mid");
  const [renderStatus, setRenderStatus] = useState<RenderStatus>("idle");
  const [renderMessage, setRenderMessage] = useState<string | undefined>();
  const [isBackendAvailable, setIsBackendAvailable] = useState(false);

  // Probe backend availability on mount
  useEffect(() => {
    fetch("http://localhost:8000/", { signal: AbortSignal.timeout(2000) })
      .then((r) => r.ok && setIsBackendAvailable(true))
      .catch(() => setIsBackendAvailable(false));
  }, []);

  const validationResult = useMemo(() => validateABC(abcContent), [abcContent]);

  const handleMidiReady = (blob: Blob, filename: string) => {
    setMidiBlob(blob);
    setMidiFilename(filename);
    setRenderStatus("success");
    setRenderMessage("MIDI ready — press Play to listen or Download to save.");
  };

  return (
    <div className="flex flex-col h-screen bg-gray-900 text-gray-100">
      {/* Header */}
      <header className="shrink-0 flex items-center gap-2 px-4 py-2 bg-gray-800 border-b border-gray-700">
        <Music2 size={18} className="text-blue-400" />
        <h1 className="text-sm font-semibold text-gray-100">
          ABC Music Editor &amp; MIDI Renderer
        </h1>
        <span className="ml-auto text-[10px] text-gray-500">
          Edit ABC notation · Validate · Render MIDI · Play
        </span>
      </header>

      {/* 3-panel layout */}
      <div className="flex flex-1 overflow-hidden">
        {/* Left panel */}
        <aside className="w-64 shrink-0 border-r border-gray-700 overflow-y-auto">
          <LeftPanel
            abcContent={abcContent}
            onABCChange={setAbcContent}
            onMidiReady={handleMidiReady}
            isBackendAvailable={isBackendAvailable}
          />
        </aside>

        {/* Center panel – ABC Editor + Validator */}
        <main className="flex-1 flex flex-col overflow-hidden">
          {/* Editor takes most space */}
          <div className="flex-1 overflow-hidden">
            <ABCEditor value={abcContent} onChange={setAbcContent} />
          </div>

          {/* Validator strip at bottom */}
          <div className="shrink-0 border-t border-gray-700 max-h-48 overflow-y-auto">
            <ABCValidator result={validationResult} />
          </div>
        </main>

        {/* Right panel */}
        <aside className="w-72 shrink-0 border-l border-gray-700 overflow-y-auto">
          <RightPanel
            renderStatus={renderStatus}
            renderMessage={renderMessage}
            midiBlob={midiBlob}
            midiFilename={midiFilename}
          />
        </aside>
      </div>
    </div>
  );
}
