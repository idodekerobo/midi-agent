"""
abc_to_midi.py – Convert score.abc → output.mid

This replaces score_to_midi.py in the pipeline.

Pipeline:
    analyze_audio.py → analysis.json
    create_abc.py    → score.abc
    abc_to_midi.py   → output.mid  (this script)

Usage:
    python abc_to_midi.py
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from midi_agent.abc_notation import abc_to_midi

ABC_PATH = "score.abc"
OUT_PATH = "output.mid"


def main():
    try:
        with open(ABC_PATH, "r") as f:
            abc_str = f.read()
    except FileNotFoundError:
        print(f"Error: {ABC_PATH} not found. Run create_abc.py first.")
        sys.exit(1)

    abc_to_midi(abc_str, OUT_PATH)
    print(f"Wrote {OUT_PATH}")


if __name__ == "__main__":
    main()
