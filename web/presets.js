// A copy of settings.json, so that the page also works without a web server.
// Copy it again after changing that file; tests/test_parity.py checks it. Surge
// patches don't apply here.

globalThis.GlassPresets = {
  "defaults": {
    "source": "glass",
    "freedom": "strict",
    "style": "glass",
    "beat": "wood",
    "lead": "piano",
    "patches": {}
  },
  "presets": {
    "Pruit Igoe": {
      "style": "glass",
      "beat": "none",
      "lead": "organ",
      "source": "glass",
      "freedom": "strict",
      "bpm": 132
    },
    "Harmonium": {
      "style": "adams",
      "beat": "none",
      "lead": "pulse",
      "source": "golden",
      "freedom": "varied"
    },
    "Shaker Loops": {
      "style": "adams",
      "beat": "none",
      "lead": "piano",
      "source": "thue-morse",
      "freedom": "varied"
    },
    "Two Pages": {
      "style": "additive",
      "beat": "none",
      "lead": "organ",
      "source": "lorenz",
      "freedom": "strict"
    },
    "Another Look": {
      "style": "additive",
      "beat": "none",
      "lead": "organ",
      "source": "golden",
      "freedom": "varied",
      "bpm": 138
    },
    "Elliptic": {
      "style": "glass",
      "beat": "wood",
      "lead": "piano",
      "source": "ecc",
      "freedom": "free"
    },
    "Glass meets Moroder": {
      "style": "glass",
      "beat": "moroder",
      "lead": "organ"
    },
    "Adams at the disco": {
      "style": "adams",
      "beat": "moroder",
      "lead": "pulse",
      "source": "golden",
      "freedom": "varied",
      "bpm": 126
    },
    "Morse Pulse": {
      "style": "adams",
      "beat": "none",
      "lead": "pulse",
      "source": "thue-morse",
      "freedom": "varied"
    }
  }
};
