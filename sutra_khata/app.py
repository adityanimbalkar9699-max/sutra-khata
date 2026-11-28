"""FastAPI backend for SutraKhata — Bharat Hands-Free Voice Munshi."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from sutra_khata.ledger import LedgerStore
from sutra_khata.models import (
    DashboardSummary,
    VoiceCommitRequest,
    VoiceCommitResponse,
    VoiceParseRequest,
    VoiceParseResult,
    WhatsAppReceipt,
)
from sutra_khata.voice_parser import parse_voice_utterance

STATIC_DIR = Path(__file__).resolve().parent / "static"
_FALLBACK_DB = (
    Path(tempfile.gettempdir()) / "sutrakhata.db"
    if os.environ.get("VERCEL")
    else Path(__file__).resolve().parents[1] / "data" / "sutrakhata.db"
)
DEFAULT_DB = Path(os.environ.get("SUTRAKHATA_DB_PATH", str(_FALLBACK_DB)))

DEMO_PRESETS: tuple[dict[str, str], ...] = (
    {
        "id": "rush-correction",
        "label": "Rush-Hour Self-Correction",
        "transcript": "Arey Ramesh bhai ka do kilo aata... nahi ruko, dhai kilo aata aur ek packet Amul doodh, 180 rupaye udhaar mein likh do—nahi 165 kar do, kal subah yaad dilana",
    },
    {
        "id": "item-swap",
        "label": "Mid-Sentence Item Swap",
        "transcript": "Sunita didi ko ek kilo aata... nahi aata rehne do, uske badle dedh kilo poha aur 115 rupaye udhaar daal do",
    },
    {
        "id": "udhaar-settle",
        "label": "Udhaar Cash Recovery",
        "transcript": "Vikram ji ne teen sau rupaye jama kiye, khate se kam kar do",
    },
    {
        "id": "cash-upi",
        "label": "Fast UPI Counter Sale",
        "transcript": "Meena ko aadha kilo toor dal aur do packet maggi, ek sau paanch rupaye UPI paid",
    },
    {
        "id": "daily-summary",
        "label": "Evening Spoken P&L",
        "transcript": "Aaj ki bikri aur total hisab batao",
    },
)


def create_app(db_path: str | Path | None = None) -> FastAPI:
    """Instantiate FastAPI application with an isolated SQLite store."""
    store = LedgerStore(db_path or DEFAULT_DB)
    app = FastAPI(title="SutraKhata Voice Munshi", version="1.0.0")
    app.state.store = store

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    def serve_index() -> FileResponse:
        index_file = STATIC_DIR / "index.html"
        if not index_file.exists():
            raise HTTPException(status_code=404, detail="Frontend bundle not found")
        return FileResponse(str(index_file))

    @app.get("/api/health")
    def api_health() -> dict[str, str]:
        return {"service": "sutra-khata", "status": "ok", "voice_engine": "bilingual-self-correct-v1"}

    @app.get("/api/presets")
    def api_presets() -> list[dict[str, str]]:
        return list(DEMO_PRESETS)

    @app.post("/api/voice/parse", response_model=VoiceParseResult)
    def api_parse_voice(payload: VoiceParseRequest) -> VoiceParseResult:
        return parse_voice_utterance(
            payload.transcript,
            known_customers=store.known_customer_names(),
        )

    @app.post("/api/voice/commit", response_model=VoiceCommitResponse)
    def api_commit_voice(payload: VoiceCommitRequest) -> VoiceCommitResponse:
        return store.commit_voice_action(payload)

    @app.post("/api/voice/undo", response_model=VoiceCommitResponse)
    def api_undo_last() -> VoiceCommitResponse:
        return store.undo_last_transaction()

    @app.get("/api/dashboard", response_model=DashboardSummary)
    def api_dashboard() -> DashboardSummary:
        return store.get_dashboard()

    @app.post("/api/customers/{customer_id}/remind", response_model=WhatsAppReceipt)
    def api_customer_remind(customer_id: int) -> WhatsAppReceipt:
        receipt = store.get_customer_reminder(customer_id)
        if receipt is None:
            raise HTTPException(status_code=404, detail="Customer not found")
        return receipt

    return app


app = create_app()
