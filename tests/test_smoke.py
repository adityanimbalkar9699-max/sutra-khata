"""Smoke test for SutraKhata root package and ASGI app factory."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sutra_khata import create_app


def test_app_factory_health(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "smoke.db")
    client = TestClient(app)
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json()["service"] == "sutra-khata"
