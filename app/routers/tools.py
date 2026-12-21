"""SlideJudge — Evaluador de presentaciones con IA — rutas demo y LTI.

1. Rúbrica: pegar/subir, interpretar con IA, revisar y confirmar.
2. Documentos: subir informe + hasta 2 referencias, ver resumen/estimación, evaluar.
3. Resultados: ficha, valoración global, apartados, checks, próximos pasos, síntesis.

Rutas /demo/* permiten probar sin LMS (sin auth, IA del servidor).
Rutas /tools/* son de producción y exigen sesión LTI de profesorado.
No hay BYOK: la IA se llama con credenciales configuradas en /admin.
"""

from __future__ import annotations

from fastapi import APIRouter, Request, UploadFile, File
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from .. import ia_client, sessions, settings_store
from .. import db
from ..tools import slides as slides_mod, evaluate as eval_mod

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")

_SESSIONS: dict[str, dict] = {}


def _state(key: str) -> dict:
    if key not in _SESSIONS:
        _SESSIONS[key] = {
            "rubric": None, "examples": [], "slides": [], "fileName": "",
            "result": None,
        }
    return _SESSIONS[key]


def _datos_payload() -> dict:
    return {
        "modelos": [m["id"] for m in slides_mod.GEMINI_MODELS],
        "default": slides_mod.DEFAULT_MODEL,
        "ia_configurada": settings_store.is_ia_configured(),
    }


def _require_ia() -> JSONResponse | None:
    try:
        ia_client.configuracion()
    except ia_client.IANotConfigured as e:
        return JSONResponse({"error": str(e)}, status_code=503)
    return None


# ---------------------------------------------------------------------------
# Páginas
# ---------------------------------------------------------------------------

@router.get("/tools", response_class=HTMLResponse)
def tools_page(request: Request):
    try:
        session = sessions.resolve_session(request)
    except HTTPException as e:
        from fastapi.responses import HTMLResponse
        return HTMLResponse("<h1>Sesión no válida</h1><p>Lanza la herramienta desde el LMS.</p>", status_code=e.status_code)
    is_instructor = bool(session["is_instructor"])
    if not is_instructor and not db.is_tool_visible_for_students(
        "slidejudge", "", session["consumer_guid"], session["resource_link_id"]
    ):
        from fastapi.responses import HTMLResponse
        return HTMLResponse("<h1>Oculto para el alumnado</h1><p>Esta herramienta está oculta por el profesorado.</p>", status_code=403)
    return templates.TemplateResponse(request, "slidejudge.html", {
        "session_token": session["token"],
        "ia_configurada": settings_store.is_ia_configured(),
    })


@router.get("/demo/slidejudge", response_class=HTMLResponse)
def demo_page(request: Request):
    if not db.is_tool_visible_for_students("slidejudge", "", "", ""):
        from fastapi.responses import HTMLResponse
        return HTMLResponse("<h1>Oculto para el alumnado</h1><p>Esta herramienta está oculta por el profesorado.</p>", status_code=403)
    return templates.TemplateResponse(request, "slidejudge.html", {
        "session_token": "demo",
        "ia_configurada": settings_store.is_ia_configured(),
    })


# ---------------------------------------------------------------------------
# APIs — demo (sin auth, usa IA del servidor) y producción (instructor)
# ---------------------------------------------------------------------------

@router.get("/demo/datos")
def demo_datos():
    return JSONResponse(_datos_payload())


@router.get("/tools/datos")
def lti_datos(request: Request):
    sessions.require_instructor(request)
    return JSONResponse(_datos_payload())


@router.post("/demo/rubrica/archivo")
async def demo_rubrica_archivo(request: Request, file: UploadFile = File(...)):
    data = await file.read()
    try:
        text = slides_mod.read_rubric(file.filename or "rubrica", data)
        _state("demo")["rubric"] = {"text": text, "source": file.filename}
        return JSONResponse({"ok": True, "text": text, "source": file.filename})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)


@router.post("/tools/rubrica/archivo")
async def lti_rubrica_archivo(request: Request, file: UploadFile = File(...)):
    sessions.require_instructor(request)
    return await demo_rubrica_archivo(request, file)


@router.post("/demo/rubrica/guardar")
async def demo_rubrica_guardar(request: Request):
    b = await request.json()
    text = (b.get("text") or "").strip()
    _state("demo")["rubric"] = {"text": text, "source": b.get("source") or "Manual"} if text else None
    return JSONResponse({"ok": True})


@router.post("/tools/rubrica/guardar")
async def lti_rubrica_guardar(request: Request):
    sessions.require_instructor(request)
    return await demo_rubrica_guardar(request)


@router.post("/demo/referencia/anadir")
async def demo_referencia_anadir(request: Request, file: UploadFile = File(...)):
    data = await file.read()
    try:
        s = slides_mod.process_file(file.filename or "referencia", data)
        st = _state("demo")
        st["examples"].append({
            "id": str(len(st["examples"]) + 1), "name": file.filename or "referencia",
            "label": (file.filename or "referencia").rsplit(".", 1)[0],
            "slides": s,
        })
        return JSONResponse({"ok": True, "count": len(st["examples"]), "slides": len(s)})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)


@router.post("/tools/referencia/anadir")
async def lti_referencia_anadir(request: Request, file: UploadFile = File(...)):
    sessions.require_instructor(request)
    return await demo_referencia_anadir(request, file)


@router.post("/demo/referencia/quitar")
async def demo_referencia_quitar(request: Request):
    b = await request.json()
    st = _state("demo")
    st["examples"] = [e for e in st["examples"] if e["id"] != b.get("id")]
    return JSONResponse({"ok": True, "count": len(st["examples"])})


@router.post("/tools/referencia/quitar")
async def lti_referencia_quitar(request: Request):
    sessions.require_instructor(request)
    return await demo_referencia_quitar(request)


@router.post("/demo/presentacion/subir")
async def demo_presentacion_subir(request: Request, file: UploadFile = File(...)):
    data = await file.read()
    try:
        s = slides_mod.process_file(file.filename or "presentacion", data)
        if not s:
            raise ValueError("No se pudieron extraer diapositivas válidas del archivo.")
        st = _state("demo")
        st["slides"] = s
        st["fileName"] = file.filename or "presentacion"
        st["result"] = None
        return JSONResponse({"ok": True, "count": len(s), "fileName": st["fileName"]})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)


@router.post("/tools/presentacion/subir")
async def lti_presentacion_subir(request: Request, file: UploadFile = File(...)):
    sessions.require_instructor(request)
    return await demo_presentacion_subir(request, file)


async def _evaluar(key: str, request: Request):
    err = _require_ia()
    if err is not None:
        return err
    b = await request.json()
    st = _state(key)
    if not st["slides"]:
        return JSONResponse({"error": "Sube primero una presentación."}, status_code=400)
    try:
        logs = []
        r = await eval_mod.evaluate(
            st["slides"], slides_mod.DEFAULT_MODEL,
            (st["rubric"] or {}).get("text", ""),
            (st["rubric"] or {}).get("source", ""),
            st["examples"],
            on_progress=lambda m: logs.append(m),
        )
        st["result"] = r
        images = [{"slideNumber": s["pageNumber"],
                   "dataUrl": f'data:{s["mimeType"]};base64,{s["base64"]}'}
                  for s in st["slides"]]
        return JSONResponse({"ok": True, "result": r, "logs": logs, "images": images})
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=502)


@router.post("/demo/evaluar")
async def demo_evaluar(request: Request):
    return await _evaluar("demo", request)


@router.post("/tools/evaluar")
async def lti_evaluar(request: Request):
    sessions.require_instructor(request)
    return await _evaluar(sessions.resolve_session(request)["token"], request)


@router.get("/demo/resultado")
def demo_resultado():
    st = _state("demo")
    images = [{"slideNumber": s["pageNumber"],
               "dataUrl": f'data:{s["mimeType"]};base64,{s["base64"]}'}
              for s in st["slides"]]
    return JSONResponse({"result": st.get("result"), "images": images})


@router.get("/tools/resultado")
def lti_resultado(request: Request):
    sessions.require_instructor(request)
    return demo_resultado()


@router.post("/demo/reset")
async def demo_reset():
    _SESSIONS["demo"] = {
        "rubric": None, "examples": [], "slides": [], "fileName": "",
        "result": None,
    }
    return JSONResponse({"ok": True})


@router.post("/tools/reset")
async def lti_reset(request: Request):
    sessions.require_instructor(request)
    token = sessions.resolve_session(request)["token"]
    _SESSIONS[token] = {
        "rubric": None, "examples": [], "slides": [], "fileName": "",
        "result": None,
    }
    return JSONResponse({"ok": True})
