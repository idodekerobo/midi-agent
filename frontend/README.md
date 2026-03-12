# ABC Music Editor & MIDI Renderer

A single-page front-end app for the **edit ABC → regenerate MIDI** workflow.

## Features

- **3-panel layout**: Inputs · ABC Editor · Output
- **ABC editor** with line numbers and syntax highlighting (CodeMirror v6)
- **Live validation**: checks for required ABC headers (X, T, M, L, Q, K) and note presence
- **Analyze to ABC**: call the local backend OR follow CLI instructions in mock mode
- **Render MIDI**: call the local backend OR follow CLI instructions in mock mode
- **MIDI playback** in-browser via Web Audio API (triangle-wave synth, no external soundfonts)
- **Download** both ABC and MIDI files

## Running Locally

### Prerequisites

- Node.js 18+
- npm 9+

### Install dependencies

```bash
cd frontend
npm install
```

### Start the development server

```bash
npm run dev
```

Open [http://localhost:3000](http://localhost:3000) in your browser.

### Build for production

```bash
npm run build
npm start
```

### Run tests

```bash
npm test                # run all tests once
npm test -- --watch     # watch mode
npm run test:ci         # CI mode (non-interactive)
```

Tests include:
- **17 unit tests** for ABC validation logic (`src/__tests__/abcValidation.test.ts`)
- **4 smoke tests** for main page rendering (`src/__tests__/smoke.test.tsx`)

---

## Usage

### Mode detection

On startup the app probes `http://localhost:8000`. If the backend is running it
operates in **API Mode**; otherwise it falls back to **Mock Mode**.

### Mock Mode workflow (no backend required)

#### Step 1 – Get ABC from audio

1. Select an audio file (.mp3 / .wav) in the left panel.
2. Click **Analyze to ABC**.
3. A copyable CLI command appears — run it in a terminal:

```bash
cd backend
uv run uvicorn main:app --reload
# then paste your audio into the chat at http://localhost:3000
# OR use abc2midi / abcmidi tools directly
```

4. Paste the resulting ABC notation into the **Paste ABC here** area, then click **Load into Editor**.

Alternatively, load an existing `.abc` file directly using the **ABC File** picker.

#### Step 2 – Edit & validate

Edit the ABC in the centre panel. The validation strip at the bottom shows:
- Which required headers are present/missing
- Whether at least one note token exists
- Non-blocking warnings (you can still render even if warnings exist)

Use **Copy** or **Download ABC** to save your work.

#### Step 3 – Render to MIDI

Click **Render MIDI**. In mock mode, a copyable CLI command appears:

```bash
# Option A — abc2midi (install with: apt install abcmidi)
abc2midi score.abc -o output.mid

# Option B — start the full backend
cd backend && uv run uvicorn main:app --reload
```

After running the command, upload the produced `.mid` file using the file picker
that appears in the left panel.

#### Step 4 – Play & download

In the right panel, use **Play / Pause / Stop** controls for in-browser playback,
or click **Download MIDI** to save the file.

---

## Stack

| Concern | Library |
|---|---|
| Framework | Next.js 16 (App Router) |
| Language | TypeScript 5 |
| Styling | Tailwind CSS 4 |
| Editor | CodeMirror v6 via `@uiw/react-codemirror` |
| MIDI parsing | `@tonejs/midi` |
| MIDI synthesis | Web Audio API (built-in) |
| Icons | `lucide-react` |
| Tests | Jest + React Testing Library |
