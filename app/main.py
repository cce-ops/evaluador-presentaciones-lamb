"""SlideJudge — Evaluador de presentaciones con IA, conectado a LAMB por LTI 1.1.

Punto de entrada FastAPI. Monta:
  - LTI launch + validación OAuth
  - Chat de estudiante (streaming desde LAMB)
  - Setup y dashboard de profesorado
  - Consola de administración (/admin) con configuración de IA
  - Evaluador de presentaciones (rúbrica, referencias, evaluación con IA del servidor)

Arranque:
    uvicorn app.main:app --host 0.0.0.0 --port 8080
"""

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import db, settings_store
from . import sso
from .routers import admin, api, chat, instructor, lti_launch, portal, tools

app = FastAPI(title="SlideJudge — Evaluador de Presentaciones (LAMB)", docs_url=None, redoc_url=None)


@app.on_event("startup")
def _startup() -> None:
    db.init_db()
    settings_store.seed_from_env()


@app.get("/healthz")
def healthz() -> JSONResponse:
    return JSONResponse({"status": "ok"})


app.include_router(admin.router)
app.include_router(lti_launch.router)
app.include_router(sso.router)
app.include_router(portal.router)
app.include_router(chat.router)
app.include_router(instructor.router)
app.include_router(tools.router)
app.include_router(api.router)

app.mount("/static", StaticFiles(directory="app/static"), name="static")

templates = Jinja2Templates(directory="app/templates")
