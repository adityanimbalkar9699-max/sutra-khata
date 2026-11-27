# SutraKhata — Hands-Free Voice Munshi for Bharat

Built for the **Scaler x Wispr Flow "India Runs on Voice"** Hackathon.

## Why Voice Comes First
Over 12 million kirana stores, sabzi/fruit mandi vendors, and small merchants across India record **60–150 mixed cash and *udhaar* (credit) transactions every day** while their hands are wet, flour-dusted, or holding weighing scales and produce. Stopping to unlock a screen, wipe hands, type English SKU names, and tap through 25+ ledger buttons during 7 PM rush hour is physically impossible.

**SutraKhata** is a voice-native commerce OS where speaking messy **Hinglish** with real-time self-corrections is the primary interface:
- **Inline Self-Correction Engine**: Automatically resolves mid-sentence edits (`"do kilo aata... nahi ruko, dhai kilo aata"`, `"180 rupaye... nahi 165 kar do"`, `"ek kilo aata... nahi aata rehne do, uske badle dedh kilo poha"`).
- **Spoken Hindi Fraction & Numeral Grounding**: Understands `paav` (0.25), `aadha` (0.5), `sava` (1.25), `dedh` (1.5), `dhai` (2.5), `saadhe teen` (3.5), `teen sau` (300), and gram-to-kg normalization.
- **2-Second Eyes-Free Spoken Readback**: Confirms customer, items, and credit delta via Hindi/Hinglish speech synthesis (`"Ramesh: 2.5 kg Aashirvaad Aata, ₹165 udhaar. Pakka?"`).
- **ACID Idempotent SQLite Ledger + UPI/WhatsApp Receipts**: Deducts SKU inventory, tracks low-stock alerts, prevents duplicate writes via idempotency keys, supports 1-command voice undo, and builds instant `upi://pay` + `wa.me` reminders.
- **Wispr Flow Native Dock + 3D WebGL Acoustic Field**: Features a live dictation box compatible with Wispr Flow's system-wide voice hotkey, Web Speech API (`en-IN`/`hi-IN`) capture, custom GLSL WebGL harmonic visualizer, and 3 studio lighting themes (*Midnight Carbon*, *Luminary Gallery*, *Saffron Brass*).

## Quickstart

```bash
git clone https://github.com/adityanimbalkar9699-max/sutra-khata.git
cd sutra-khata
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn sutra_khata.app:app --reload --port 8000
```

Open `http://127.0.0.1:8000` in Chrome/Edge.

## Verification

```bash
pytest -q
```
