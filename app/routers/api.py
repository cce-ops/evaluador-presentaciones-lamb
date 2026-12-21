"""Endpoint proxy de análisis con IA.

El frontend envía los archivos (ya extraídos en el navegador o en servidor) y
este endpoint los reenvía al servicio de IA configurado por el administrador
en `/admin` (`ia_base_url`, `ia_api_key`, `ia_model`). No hay BYOK: el
navegador nunca ve ni envía claves de IA.

El formato de llamada usa un esquema compatible con Gemini generateContent;
si el proveedor de la universidad cambia, solo hay que adaptar
`app/ia_client.py`.
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from .. import ia_client

router = APIRouter()


# Alias mantenidos por compatibilidad con pruebas y otras herramientas del bloque.
_texto_desde_respuesta = ia_client._texto_desde_respuesta
_parsear_json_de_texto = ia_client._parsear_json_de_texto
_normalizar_ia_respuesta = ia_client.normalizar_respuesta


@router.post("/api/analizar")
async def api_analizar(request: Request):
    try:
        ia_client.configuracion()
    except ia_client.IANotConfigured as e:
        return JSONResponse({"error": str(e)}, status_code=500)

    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "Cuerpo de petición inválido."}, status_code=400)
    if not isinstance(body, dict):
        return JSONResponse({"error": "Cuerpo de petición inválido."}, status_code=400)

    tarea = body.get("tarea", "inventario")
    archivos = body.get("archivos", [])  # metadatos de archivos (informativo)
    prompt = body.get("prompt", "")
    partes_extra = body.get("partes", [])

    try:
        data = await ia_client.generar_texto(
            prompt if isinstance(prompt, str) else str(prompt or ""),
            partes_extra=partes_extra if isinstance(partes_extra, list) else [],
            max_tokens=1200,
            timeout=90.0,
        )
    except ia_client.IANotConfigured as e:
        return JSONResponse({"error": str(e)}, status_code=500)
    except ia_client.IAError as e:
        return JSONResponse({"error": str(e)}, status_code=502)

    resultado = ia_client.normalizar_respuesta(data)
    # Se añaden metadatos útiles sin incluir nunca credenciales.
    resultado["tarea"] = tarea
    resultado["archivos"] = archivos if isinstance(archivos, list) else []
    return JSONResponse(resultado)


@router.get("/api/healthz")
async def api_healthz():
    return JSONResponse({"status": "ok"})
