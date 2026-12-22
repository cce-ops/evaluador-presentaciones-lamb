"""Portal del Bloque 4 — Evaluación con IA.

Página de entrada única del bloque. El LTI launch aterriza aquí; desde aquí
se abre cada herramienta (la propia app para el evaluador de presentaciones y
las otras tres mediante un pase SSO firmado).
"""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from .. import config, db, sessions
from ..sso import make_pass

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")

TOOLS = [
    {
        "id": "presentaciones",
        "icon": "🎯",
        "label": "Evaluador de Presentaciones",
        "desc": "Analiza diapositivas con IA: contenido, estructura, diseño y comunicación.",
        "url_key": "self",
        "instructor_only": False,
    },
    {
        "id": "projectjudge",
        "icon": "⚖️",
        "label": "Evaluador de Proyectos",
        "desc": "Evalúa informes de proyectos con rúbrica, referencias y síntesis.",
        "url_key": "TOOL_PROJECTJUDGE_URL",
        "instructor_only": True,
    },
    {
        "id": "generador",
        "icon": "📝",
        "label": "Generador de Exámenes",
        "desc": "Genera y corrige exámenes a partir de apuntes, con análisis de desarrollo.",
        "url_key": "TOOL_GENERADOR_URL",
        "instructor_only": True,
    },
    {
        "id": "lids",
        "icon": "🛎️",
        "label": "Rueda LIDS",
        "desc": "Diagnóstico de producto o servicio con radar de madurez y sugerencias.",
        "url_key": "TOOL_LIDS_URL",
        "instructor_only": False,
    },
]


DEMO_PATHS = {
    "projectjudge": "/demo/projectjudge",
    "generador": "/demo/generador",
    "lids": "/demo/lids",
}


@router.get("/demo", response_class=HTMLResponse)
def portal_demo(request: Request):
    items = []
    for t in TOOLS:
        if t["url_key"] == "self":
            href = "/demo/slidejudge"
            configured = True
        else:
            base = (getattr(config, t["url_key"], "") or "").rstrip("/")
            configured = bool(base)
            href = f"{base}{DEMO_PATHS[t['id']]}" if configured else ""
        items.append({**t, "href": href, "configured": configured})
    return templates.TemplateResponse(request, "portal.html", {
        "session_token": "demo",
        "is_instructor": False,
        "demo": True,
        "tools": items,
    })


@router.get("/portal", response_class=HTMLResponse)
def portal(request: Request):
    session = sessions.resolve_session(request)
    user = db.get_user(session["user_id"])
    pase = make_pass(user, session) if user else ""
    items = []
    for t in TOOLS:
        if t["instructor_only"] and not session["is_instructor"]:
            continue
        if t["url_key"] == "self":
            href = f"/tools?session={session['token']}"
            configured = True
        else:
            base = (getattr(config, t["url_key"], "") or "").rstrip("/")
            configured = bool(base and pase)
            href = f"{base}/sso?t={pase}" if configured else ""
        items.append({**t, "href": href, "configured": configured})
    return templates.TemplateResponse(request, "portal.html", {
        "session_token": session["token"],
        "is_instructor": session["is_instructor"],
        "tools": items,
    })
