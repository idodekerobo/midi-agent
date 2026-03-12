"use client";

import { CheckCircle, XCircle, AlertTriangle } from "lucide-react";
import { type ABCValidationResult, type RequiredHeader } from "@/lib/abcValidation";

interface ABCValidatorProps {
  result: ABCValidationResult;
}

const HEADER_ORDER: RequiredHeader[] = ["X", "T", "M", "L", "Q", "K"];

export function ABCValidator({ result }: ABCValidatorProps) {
  const { headers, hasNotes, isEmpty } = result;

  if (isEmpty) {
    return (
      <div className="p-3 bg-gray-800 rounded text-xs text-gray-400">
        <p className="text-gray-500">Start editing to see validation.</p>
      </div>
    );
  }

  return (
    <div className="p-3 bg-gray-800 rounded text-xs space-y-2">
      <p className="text-gray-400 font-semibold uppercase tracking-wide text-[10px]">
        Required Headers
      </p>
      <ul className="space-y-1">
        {HEADER_ORDER.map((key) => {
          const h = headers[key];
          return (
            <li key={key} className="flex items-center gap-2">
              {h.present ? (
                <CheckCircle size={12} className="text-green-400 shrink-0" />
              ) : (
                <XCircle size={12} className="text-red-400 shrink-0" />
              )}
              <span
                className={`font-mono ${
                  h.present ? "text-green-300" : "text-red-300"
                }`}
              >
                {h.label}
              </span>
              <span className="text-gray-500">{h.description}</span>
            </li>
          );
        })}
      </ul>

      {/* Notes check */}
      <div className="pt-1 border-t border-gray-700">
        <div className="flex items-center gap-2">
          {hasNotes ? (
            <CheckCircle size={12} className="text-green-400 shrink-0" />
          ) : (
            <XCircle size={12} className="text-red-400 shrink-0" />
          )}
          <span
            className={`font-mono ${hasNotes ? "text-green-300" : "text-red-300"}`}
          >
            Notes
          </span>
          <span className="text-gray-500">At least one note in body</span>
        </div>
      </div>

      {/* Warnings */}
      {result.warnings.length > 0 && (
        <div className="pt-1 space-y-1">
          {result.warnings.map((w, i) => (
            <div key={i} className="flex items-start gap-2 text-yellow-400">
              <AlertTriangle size={12} className="shrink-0 mt-0.5" />
              <span>{w}</span>
            </div>
          ))}
        </div>
      )}

      {result.isValid && (
        <div className="pt-1 text-green-400 font-semibold flex items-center gap-1">
          <CheckCircle size={12} />
          <span>ABC looks valid — ready to render!</span>
        </div>
      )}
    </div>
  );
}
