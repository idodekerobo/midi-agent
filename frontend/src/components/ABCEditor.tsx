"use client";

import { useCallback, useRef } from "react";
import CodeMirror, { type ReactCodeMirrorRef } from "@uiw/react-codemirror";
import { oneDark } from "@codemirror/theme-one-dark";
import { EditorView } from "@codemirror/view";
import { Copy, Download } from "lucide-react";

interface ABCEditorProps {
  value: string;
  onChange: (value: string) => void;
}

const abcTheme = EditorView.theme({
  "&": {
    height: "100%",
    fontSize: "13px",
  },
  ".cm-scroller": {
    fontFamily: "var(--font-geist-mono), 'Courier New', monospace",
    overflow: "auto",
  },
  ".cm-content": {
    padding: "8px 0",
  },
});

export function ABCEditor({ value, onChange }: ABCEditorProps) {
  const editorRef = useRef<ReactCodeMirrorRef>(null);

  const handleCopy = useCallback(() => {
    navigator.clipboard.writeText(value).catch(console.error);
  }, [value]);

  const handleDownload = useCallback(() => {
    const blob = new Blob([value], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "score.abc";
    a.click();
    URL.revokeObjectURL(url);
  }, [value]);

  return (
    <div className="flex flex-col h-full">
      {/* Toolbar */}
      <div className="flex items-center justify-between px-3 py-2 bg-gray-800 border-b border-gray-700 shrink-0">
        <span className="text-xs text-gray-400 font-mono">ABC Notation Editor</span>
        <div className="flex gap-2">
          <button
            onClick={handleCopy}
            title="Copy ABC"
            className="flex items-center gap-1 px-2 py-1 text-xs text-gray-300 hover:text-white hover:bg-gray-700 rounded transition-colors"
          >
            <Copy size={12} />
            Copy
          </button>
          <button
            onClick={handleDownload}
            title="Download .abc file"
            className="flex items-center gap-1 px-2 py-1 text-xs text-gray-300 hover:text-white hover:bg-gray-700 rounded transition-colors"
          >
            <Download size={12} />
            Download ABC
          </button>
        </div>
      </div>

      {/* Editor */}
      <div className="flex-1 overflow-hidden">
        <CodeMirror
          ref={editorRef}
          value={value}
          onChange={onChange}
          theme={oneDark}
          extensions={[abcTheme]}
          height="100%"
          style={{ height: "100%" }}
          basicSetup={{
            lineNumbers: true,
            highlightActiveLine: true,
            highlightSelectionMatches: true,
            autocompletion: false,
            foldGutter: false,
            indentOnInput: false,
          }}
        />
      </div>
    </div>
  );
}
