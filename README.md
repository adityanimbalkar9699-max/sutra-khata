# SutraKhata — Hands-Free Voice Munshi for Bharat

Built for the **Scaler x Wispr Flow "India Runs on Voice"** Hackathon (`Livelihoods and small business`).

## One-Command Startup (Docker)

```bash
docker compose up --build
```

Then open **http://localhost:8000** in Chrome or Edge.

## Local Python Quickstart (Alternative)

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m sutra_khata --host 127.0.0.1 --port 8000
```

## Why Voice Comes First
Over 12 million kirana stores, sabzi/fruit mandi vendors, and small merchants across India record **60–150 mixed cash and *udhaar* (credit) transactions every day** while their hands are wet, flour-dusted, or holding weighing scales and produce. Stopping to wipe hands, unlock a phone, type English SKU names, and tap through 25+ ledger screens during 7 PM rush hour is physically impossible.

**SutraKhata** is a voice-native commerce OS where speaking messy **Hinglish** with real-time self-corrections is the primary interface:
- **Inline Self-Correction Engine (`sutra_khata/voice_parser.py`)**: Resolves mid-sentence edits (`"do kilo aata... nahi ruko, dhai kilo aata"`, `"180 rupaye... nahi 165 kar do"`, `"ek kilo aata... nahi aata rehne do, uske badle dedh kilo poha"`).
- **Spoken Hindi Fraction & Numeral Grounding**: Understands `paav` (0.25), `aadha` (0.5), `sava` (1.25), `dedh` (1.5), `dhai` (2.5), `saadhe teen` (3.5), `teen sau` (300), and gram-to-kg normalization.
- **2-Second Eyes-Free Spoken Readback**: Confirms customer, items, and credit delta via `hi-IN` speech synthesis before committing.
- **ACID Idempotent SQLite Ledger (`sutra_khata/ledger.py`)**: Deducts SKU inventory, tracks low-stock alerts, prevents duplicate writes via idempotency keys, supports 1-command voice undo, and builds instant `upi://pay` + `wa.me` reminders.
- **3D WebGL Acoustic UI (`sutra_khata/static/`)**: Custom GLSL harmonic visualizer, Wispr Flow hotkey-ready dictation box, live self-correction strikethrough diff, and 3 studio lighting themes (*Midnight Carbon*, *Luminary Gallery*, *Saffron Brass*).

## Verification

```bash
pytest -q
```
