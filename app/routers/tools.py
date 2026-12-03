"""SlideJudge — Evaluador de presentaciones con IA — rutas demo y LTI."""

from __future__ import annotations

from fastapi import APIRouter, Request, UploadFile, File
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from .. import sessions
from ..tools import slides as slides_mod, evaluate as eval_mod

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")

_SESSIONS: dict[str, dict] = {}


def _key(request: Request, demo: bool) -> str:
    return "demo" if demo else sessions.resolve_session(request)["token"]


def _state(request: Request, demo: bool) -> dict:
    k = _key(request, demo)
    if k not in _SESSIONS:
        _SESSIONS[k] = {
            "rubric": None, "examples": [], "slides": [], "fileName": "",
            "result": None, "api_key": "", "model": eval_mod.DEFAULT_MODEL,
        }
    return _SESSIONS[k]


def _ctx(request: Request, demo: bool) -> dict:
    return {"session_token": "demo" if demo else sessions.resolve_session(request)["token"]}


@router.get("/tools", response_class=HTMLResponse)
def tools_page(request: Request):
    return templates.TemplateResponse(request, "slidejudge.html", _ctx(request, False))

@router.get("/demo/slidejudge", response_class=HTMLResponse)
def demo_page(request: Request):
    return templates.TemplateResponse(request, "slidejudge.html", _ctx(request, True))


@router.get("/demo/datos")
def demo_datos(request: Request):
    return JSONResponse({"modelos": slides_mod.GEMINI_MODELS, "default": slides_mod.DEFAULT_MODEL})


@router.post("/demo/config")
async def demo_config(request: Request):
    b = await request.json()
    state = _state(request, True)
    state["api_key"] = b.get("api_key", "").strip()
    state["model"] = b.get("modelo") or slides_mod.DEFAULT_MODEL
    return JSONResponse({"ok": True})


@router.post("/demo/probar")
async def demo_probar(request: Request):
    b = await request.json()
    key = b.get("api_key", "").strip()
    modelo = b.get("modelo") or slides_mod.DEFAULT_MODEL
    if not key:
        return JSONResponse({"ok": False, "error": "Pega tu clave primero."})
    try:
        eval_mod._call_model(key, modelo, [{"text": "Responde {\"ok\": true}"}])
        return JSONResponse({"ok": True})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)})


@router.post("/demo/rubrica/archivo")
async def demo_rubrica_archivo(request: Request, file: UploadFile = File(...)):
    data = await file.read()
    try:
        text = slides_mod.read_rubric(file.filename or "rubrica", data)
        state = _state(request, True)
        state["rubric"] = {"text": text, "source": file.filename}
        return JSONResponse({"ok": True, "text": text, "source": file.filename})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)


@router.post("/demo/rubrica/guardar")
async def demo_rubrica_guardar(request: Request):
    b = await request.json()
    state = _state(request, True)
    text = (b.get("text") or "").strip()
    state["rubric"] = {"text": text, "source": b.get("source") or "Manual"} if text else None
    return JSONResponse({"ok": True})


@router.post("/demo/referencia/anadir")
async def demo_referencia_anadir(request: Request, file: UploadFile = File(...)):
    data = await file.read()
    try:
        s = slides_mod.process_file(file.filename or "referencia", data)
        state = _state(request, True)
        nombre = file.filename or "referencia"
        state["examples"].append({
            "id": str(len(state["examples"]) + 1), "name": nombre,
            "label": nombre.rsplit(".", 1)[0], "slides": s,
        })
        return JSONResponse({"ok": True, "count": len(state["examples"]), "slides": len(s)})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)


@router.post("/demo/referencia/quitar")
async def demo_referencia_quitar(request: Request):
    b = await request.json()
    state = _state(request, True)
    state["examples"] = [e for e in state["examples"] if e["id"] != b.get("id")]
    return JSONResponse({"ok": True, "count": len(state["examples"])})


@router.post("/demo/presentacion/subir")
async def demo_presentacion_subir(request: Request, file: UploadFile = File(...)):
    data = await file.read()
    try:
        s = slides_mod.process_file(file.filename or "presentacion", data)
        if not s:
            raise ValueError("No se pudieron extraer diapositivas válidas del archivo.")
        state = _state(request, True)
        state["slides"] = s
        state["fileName"] = file.filename or "presentacion"
        state["result"] = None
        return JSONResponse({"ok": True, "count": len(s), "fileName": state["fileName"]})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)


@router.post("/demo/evaluar")
async def demo_evaluar(request: Request):
    state = _state(request, True)
    if not state["api_key"]:
        return JSONResponse({"error": "Primero introduce tu API key de Gemini."}, status_code=400)
    if not state["slides"]:
        return JSONResponse({"error": "Sube primero una presentación."}, status_code=400)
    try:
        logs = []
        r = eval_mod.evaluate(
            state["api_key"], state["slides"], state["model"],
            (state["rubric"] or {}).get("text", ""), (state["rubric"] or {}).get("source", ""),
            state["examples"], on_progress=lambda m: logs.append(m),
        )
        state["result"] = r
        # Incluir las imágenes de las diapositivas para el feedback visual
        images = [{"slideNumber": s["pageNumber"],
                   "dataUrl": f'data:{s["mimeType"]};base64,{s["base64"]}'}
                  for s in state["slides"]]
        return JSONResponse({"ok": True, "result": r, "logs": logs, "images": images})
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=400)


@router.get("/demo/resultado")
def demo_resultado(request: Request):
    state = _state(request, True)
    images = [{"slideNumber": s["pageNumber"],
               "dataUrl": f'data:{s["mimeType"]};base64,{s["base64"]}'}
              for s in state["slides"]]
    return JSONResponse({"result": state.get("result"), "images": images})


@router.post("/demo/reset")
async def demo_reset(request: Request):
    _SESSIONS["demo"] = {
        "rubric": None, "examples": [], "slides": [], "fileName": "",
        "result": None, "api_key": "", "model": eval_mod.DEFAULT_MODEL,
    }
    return JSONResponse({"ok": True})
