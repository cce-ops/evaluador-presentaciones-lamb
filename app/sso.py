"""Pase SSO firmado entre el portal de bloque y las herramientas.

El portal (una app LTI) firma un pase breve con PORTAL_SSO_SECRET. Cada
herramienta del bloque verifica la firma, crea su sesión local y redirige a
su página /tools. Así el alumnado entra una sola vez por el portal y no
necesita un lanzamiento LTI por herramienta.
"""

import base64
import hashlib
import hmac
import json
import time

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import config, db, sessions

router = APIRouter()

PASS_TTL_SECONDS = 120


def _b64e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign_payload(payload: dict, secret: str) -> str:
    body = _b64e(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    sig = _b64e(hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify_pass(token: str, secret: str) -> dict | None:
    try:
        body, sig = token.split(".", 1)
        expected = _b64e(hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            return None
        payload = json.loads(_b64d(body).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def make_pass(user, session, ttl: int = PASS_TTL_SECONDS) -> str:
    secret = getattr(config, "PORTAL_SSO_SECRET", "")
    if not secret:
        return ""
    payload = {
        "sub": user["lti_user_id"],
        "username": user["username"] or "",
        "name": user["full_name"] or "",
        "email": user["email"] or "",
        "consumer_guid": session["consumer_guid"],
        "resource_link_id": session["resource_link_id"],
        "instructor": bool(session["is_instructor"]),
        "exp": int(time.time()) + ttl,
    }
    return sign_payload(payload, secret)


@router.get("/sso")
def sso(request: Request, t: str = ""):
    secret = getattr(config, "PORTAL_SSO_SECRET", "")
    if not secret:
        return HTMLResponse(
            "<h1>Pase no configurado</h1><p>Falta PORTAL_SSO_SECRET en esta herramienta.</p>",
            status_code=503,
        )
    payload = verify_pass(t, secret)
    if not payload:
        return HTMLResponse(
            "<h1>Pase no válido o caducado</h1><p>Vuelve a abrir la herramienta desde el portal del bloque.</p>",
            status_code=401,
        )
    user_id = db.upsert_user(
        lti_user_id=payload.get("sub", ""),
        consumer_guid=payload.get("consumer_guid", ""),
        username=payload.get("username", ""),
        full_name=payload.get("name", ""),
        email=payload.get("email", ""),
    )
    token = sessions.create_session(
        user_id,
        payload.get("resource_link_id", ""),
        payload.get("consumer_guid", ""),
        bool(payload.get("instructor")),
    )
    dest = getattr(config, "SSO_DEST", "/tools")
    response = RedirectResponse(url=f"{dest}?session={token}", status_code=303)
    response.set_cookie(
        "tool_session", token, httponly=True, samesite="none", secure=True,
        max_age=config.SESSION_HOURS * 3600,
    )
    return response
