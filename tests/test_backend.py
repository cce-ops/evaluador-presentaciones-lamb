"""Pruebas de backend del evaluador de presentaciones (Bloque 4)."""

import os

os.environ.setdefault("ADMIN_USERNAME", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "admin123")
os.environ.setdefault("PUBLIC_BASE_URL", "http://testserver")
os.environ.setdefault("TOOL_DB_PATH", "data/test_tool.db")

import time  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app import db, settings_store  # noqa: E402


def _client():
    return TestClient(app)


def _make_session(instructor: bool = True) -> str:
    db.init_db()
    uid = db.upsert_user(
        f"u-{int(time.time_ns())}", "ctx-eval",
        "profe" if instructor else "alumno", "Persona Test", "test@example.com",
    )
    from app import sessions
    return sessions.create_session(uid, "rl-eval", "ctx-eval", instructor)


def test_healthz():
    with _client() as c:
        r = c.get("/healthz")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_demo_datos():
    with _client() as c:
        r = c.get("/demo/datos")
    assert r.status_code == 200
    data = r.json()
    assert "modelos" in data and "default" in data and "ia_configurada" in data


def test_tools_datos_requiere_instructor():
    alumno_token = _make_session(False)
    prof_token = _make_session(True)

    with _client() as c:
        assert c.get("/tools/datos").status_code == 401
        assert c.get(f"/tools/datos?session={alumno_token}").status_code == 403
        r = c.get(f"/tools/datos?session={prof_token}")
        assert r.status_code == 200, r.text


def test_demo_pagina_sin_auth():
    with _client() as c:
        r = c.get("/demo/slidejudge")
    assert r.status_code == 200


def test_tools_pagina_requiere_instructor():
    prof_token = _make_session(True)
    with _client() as c:
        r = c.get(f"/tools?session={prof_token}")
        assert r.status_code == 200, r.text


def test_admin_persistencia_ia():
    settings_store.set_value("ia_base_url", "https://ia.test/v1")
    settings_store.set_value("ia_api_key", "secreto-ia")
    settings_store.set_value("ia_model", "gemini-pro")
    assert settings_store.is_ia_configured() is True
    view = settings_store.public_view()
    assert view["ia_base_url"] == "https://ia.test/v1"
    assert "ia_api_key" not in view
    assert view["ia_api_key_set"] is True
