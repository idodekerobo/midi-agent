/**
 * Smoke test – ensures the main page renders without crashing.
 *
 * We mock heavy client-side libraries (CodeMirror, @tonejs/midi) to keep
 * the test environment lean.
 */

import React from "react";
import { render, screen } from "@testing-library/react";

// ---------------------------------------------------------------------------
// Mocks
// ---------------------------------------------------------------------------

// Mock CodeMirror (client-only, not compatible with jsdom)
jest.mock("@uiw/react-codemirror", () => ({
  __esModule: true,
  default: ({ value }: { value: string }) => (
    <textarea data-testid="codemirror-mock" defaultValue={value} />
  ),
}));

jest.mock("@codemirror/theme-one-dark", () => ({
  oneDark: {},
}));

jest.mock("@codemirror/view", () => ({
  EditorView: { theme: () => ({}) },
}));

// Mock Tone.js / @tonejs/midi
jest.mock("@tonejs/midi", () => ({
  Midi: jest.fn().mockImplementation(() => ({
    duration: 10,
    tracks: [],
  })),
}));

// Mock next/font/google used in layout
jest.mock("next/font/google", () => ({
  Geist: () => ({ variable: "--font-geist-sans", className: "" }),
  Geist_Mono: () => ({ variable: "--font-geist-mono", className: "" }),
}));

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

// Lazy import after mocks are registered
const getPage = () =>
  import("../app/page").then((m) => m.default);

describe("Main page smoke test", () => {
  beforeEach(() => {
    // Stub fetch for backend probe
    global.fetch = jest.fn().mockRejectedValue(new Error("no backend"));
  });

  afterEach(() => {
    jest.resetAllMocks();
  });

  it("renders the ABC editor page without crashing", async () => {
    const Page = await getPage();
    render(<Page />);
    // Header should be present
    expect(
      screen.getByText(/ABC Music Editor/i)
    ).toBeInTheDocument();
  });

  it("renders the left panel inputs section", async () => {
    const Page = await getPage();
    render(<Page />);
    expect(screen.getByText(/Inputs/i)).toBeInTheDocument();
  });

  it("renders the output / right panel section", async () => {
    const Page = await getPage();
    render(<Page />);
    // "Output" heading appears in the right panel; may appear more than once
    const outputElements = screen.getAllByText(/^Output$/i);
    expect(outputElements.length).toBeGreaterThan(0);
  });

  it("renders validation section with required headers", async () => {
    const Page = await getPage();
    render(<Page />);
    // The starter template fills in all headers so the validator shows them
    expect(screen.getByText(/Required Headers/i)).toBeInTheDocument();
  });
});
