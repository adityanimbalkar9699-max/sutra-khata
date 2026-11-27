"""Integration tests for SutraKhata FastAPI endpoints and SQLite ACID ledger."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sutra_khata.app import create_app


def _make_client(tmp_path: Path) -> TestClient:
    app = create_app(db_path=tmp_path / "test_sutrakhata.db")
    return TestClient(app)


def test_health_presets_and_seeded_dashboard(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    presets = client.get("/api/presets")
    assert presets.status_code == 200
    assert len(presets.json()) >= 4

    dash = client.get("/api/dashboard")
    assert dash.status_code == 200
    body = dash.json()
    assert len(body["customers"]) >= 5
    assert len(body["inventory"]) >= 10
    assert body["total_outstanding_udhaar_inr"] > 0


def test_parse_commit_idempotency_and_undo_lifecycle(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    dash_before = client.get("/api/dashboard").json()
    ramesh_before = next(c for c in dash_before["customers"] if c["name"] == "Ramesh")["balance_inr"]
    aata_before = next(i for i in dash_before["inventory"] if i["sku_id"] == "SKU-AATA-01")["stock_qty"]

    parsed = client.post(
        "/api/voice/parse",
        json={
            "transcript": "Ramesh bhai ka do kilo aata... nahi ruko, dhai kilo aata, 165 rupaye udhaar likh do",
            "language_hint": "hinglish",
        },
    )
    assert parsed.status_code == 200
    p_data = parsed.json()
    assert p_data["customer_name"] == "Ramesh"
    assert p_data["amount_inr"] == 165.0

    commit_payload = {
        "idempotency_key": "tx-ramesh-001",
        "raw_transcript": p_data["raw_transcript"],
        "cleaned_transcript": p_data["cleaned_transcript"],
        "intent": p_data["intent"],
        "customer_name": p_data["customer_name"],
        "items": p_data["items"],
        "amount_inr": p_data["amount_inr"],
        "reminder_text": p_data["reminder_text"],
        "corrections": p_data["corrections"],
        "confidence": p_data["confidence"],
    }

    c1 = client.post("/api/voice/commit", json=commit_payload)
    assert c1.status_code == 200
    c1_data = c1.json()
    assert c1_data["committed"] is True
    assert c1_data["duplicate_prevented"] is False
    assert c1_data["whatsapp_receipt"] is not None
    assert "upi://pay?" in c1_data["whatsapp_receipt"]["upi_uri"]

    # Replay same idempotency_key -> balance must NOT double-increment
    c2 = client.post("/api/voice/commit", json=commit_payload)
    assert c2.status_code == 200
    assert c2.json()["duplicate_prevented"] is True

    dash_after = client.get("/api/dashboard").json()
    ramesh_after = next(c for c in dash_after["customers"] if c["name"] == "Ramesh")["balance_inr"]
    aata_after = next(i for i in dash_after["inventory"] if i["sku_id"] == "SKU-AATA-01")["stock_qty"]

    assert ramesh_after == round(ramesh_before + 165.0, 2)
    assert aata_after == round(aata_before - 2.5, 3)

    # Undo restores balance and stock atomically
    undo = client.post("/api/voice/undo")
    assert undo.status_code == 200
    assert undo.json()["committed"] is True

    dash_reverted = client.get("/api/dashboard").json()
    ramesh_reverted = next(c for c in dash_reverted["customers"] if c["name"] == "Ramesh")["balance_inr"]
    aata_reverted = next(i for i in dash_reverted["inventory"] if i["sku_id"] == "SKU-AATA-01")["stock_qty"]
    assert ramesh_reverted == ramesh_before
    assert aata_reverted == aata_before


def test_settlement_and_customer_reminder_endpoints(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    parsed = client.post(
        "/api/voice/parse",
        json={"transcript": "Vikram ji ne teen sau rupaye jama kiye"},
    ).json()
    commit = client.post(
        "/api/voice/commit",
        json={
            "idempotency_key": "tx-vikram-settle-1",
            "raw_transcript": parsed["raw_transcript"],
            "cleaned_transcript": parsed["cleaned_transcript"],
            "intent": parsed["intent"],
            "customer_name": parsed["customer_name"],
            "items": parsed["items"],
            "amount_inr": parsed["amount_inr"],
            "corrections": parsed["corrections"],
            "confidence": parsed["confidence"],
        },
    )
    assert commit.status_code == 200
    dash = client.get("/api/dashboard").json()
    vikram = next(c for c in dash["customers"] if c["name"] == "Vikram")
    assert vikram["balance_inr"] == 340.0

    rem = client.post(f"/api/customers/{vikram['id']}/remind")
    assert rem.status_code == 200
    assert "wa.me/" in rem.json()["whatsapp_url"]

    missing = client.post("/api/customers/99999/remind")
    assert missing.status_code == 404
