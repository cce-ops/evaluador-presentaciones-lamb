"""Evaluación de presentaciones con Gemini — portada de src/lib/gemini.ts.

Sin puntuaciones numéricas (solo feedback cualitativo) para no condicionar al
profesor. Devuelve: overallAssessment (Correcto|Mejorable|Incompleta), summary,
criteria[] y slides[] con strengths/improvements.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any, Callable

from .slides import GEMINI_MODELS, VALID_MODEL_IDS, DEFAULT_MODEL

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/"

EVALUATION_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "overallAssessment": {"type": "STRING", "description": "Correcto, Mejorable o Incompleta"},
        "summary": {"type": "STRING", "description": "Resumen general 2-3 frases"},
        "criteria": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "name": {"type": "STRING"}, "feedback": {"type": "STRING"}},
            "required": ["name", "feedback"]}},
        "slides": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "slideNumber": {"type": "NUMBER"}, "title": {"type": "STRING"},
            "strengths": {"type": "ARRAY", "items": {"type": "STRING"}},
            "improvements": {"type": "ARRAY", "items": {"type": "STRING"}}},
            "required": ["slideNumber", "title", "strengths", "improvements"]}},
    },
    "required": ["overallAssessment", "summary", "criteria", "slides"],
}


PROMPT_BASE = """Eres un experto en evaluación de presentaciones académicas y profesionales. Analiza cada diapositiva de la presentación proporcionada como imágenes y evalúa la presentación completa.

Cada imagen corresponde a una diapositiva en orden secuencial (diapositiva 1, 2, 3, etc.).

Evalúa los siguientes 4 criterios principales (SOLO feedback cualitativo, SIN puntuaciones numéricas):
1. "Estructura": Organización lógica del contenido, flujo de ideas, introducción, desarrollo y conclusión.
2. "Diseño visual": Uso de colores, tipografía, imágenes, consistencia visual, legibilidad y aprovechamiento del espacio.
3. "Claridad del texto": Concisión, redacción clara, ausencia de texto excesivo, uso efectivo de viñetas y títulos.
4. "Dominio del tema": Profundidad del contenido, precisión, relevancia y calidad de la información presentada.

Para cada criterio, proporciona ÚNICAMENTE un comentario cualitativo (qué está bien, qué está mal, qué se puede mejorar). NO incluyas puntuaciones numéricas de ningún tipo.

Para cada diapositiva individual, proporciona:
- Un título descriptivo
- 1-3 puntos fuertes (strengths)
- 1-3 recomendaciones de mejora (improvements)

Proporciona también:
- overallAssessment: Una evaluación general cualitativa con EXACTAMENTE uno de estos tres valores:
  * "Correcto" - si la presentación en general está bien (cumple expectativas, buen nivel)
  * "Mejorable" - si la presentación es suficiente pero tiene áreas claras de mejora
  * "Incompleta" - si la presentación es insuficiente, tiene carencias importantes o no cumple el mínimo
- summary: Un resumen general de 2-3 frases sobre la calidad de la presentación

MUY IMPORTANTE: NO des NINGUNA nota numérica en ningún campo (ni global, ni por criterio, ni por diapositiva). Solo feedback cualitativo: lo que está bien, lo que está mal, lo que falta y lo que se puede mejorar. Esto es para no condicionar al profesor, que puede tener sus propios criterios de calificación.

Responde en español."""


def build_prompt(rubric_text: str = "", rubric_source: str = "", examples: list[dict] | None = None) -> str:
    prompt = PROMPT_BASE
    if rubric_text:
        prompt += (f"\n\n## RÚBRICA DE EVALUACIÓN (Fuente: {rubric_source or 'Manual'})\n\n"
                   "Debes evaluar la presentación comparándola explícitamente con la siguiente rúbrica. "
                   "Ajusta tu feedback cualitativo a los criterios y estándares definidos en ella "
                   f"(NO asignes puntuaciones numéricas):\n\n{rubric_text}")
    if examples:
        n = len(examples)
        prompt += (f"\n\n## PRESENTACIONES DE REFERENCIA\n\nA continuación se proporcionan {n} "
                   f"{'presentación de referencia' if n == 1 else 'presentaciones de referencia'} "
                   "(de años anteriores o ejemplos). Úsalas como estándar de comparación al evaluar "
                   "la presentación del usuario. Cada conjunto de imágenes etiquetado como "
                   '"REFERENCIA" es un ejemplo contra el que debes comparar.')
        for ex in examples:
            prompt += f'\n- "{ex.get("label") or ex.get("name","")}" ({ex.get("name","")}): {len(ex.get("slides",[]))} diapositivas de referencia.'
        prompt += "\n\nCompara explícitamente la presentación del usuario con estas referencias en tu feedback, destacando diferencias en calidad, diseño y profundidad."
    return prompt


def _is_transient(e: Exception) -> bool:
    msg = str(e).lower()
    code = getattr(e, "code", None)
    return code in (429, 503) or any(s in msg for s in ("503", "429", "high demand", "unavailable", "timeout"))


def _call_model(api_key: str, model: str, parts: list[dict]) -> dict[str, Any]:
    body = json.dumps({
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"responseMimeType": "application/json", "responseSchema": EVALUATION_SCHEMA},
    }).encode("utf-8")
    url = f"{GEMINI_URL}{model}:generateContent"
    req = urllib.request.Request(url, data=body, headers={
        "Content-Type": "application/json", "x-goog-api-key": api_key})
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detalle = ""
        try:
            detalle = json.loads(e.read().decode("utf-8")).get("error", {}).get("message", "")
        except Exception:
            pass
        err = RuntimeError(f"HTTP {e.code}: {detalle}")
        setattr(err, "code", e.code)
        raise err
    text = ""
    try:
        text = data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError):
        pass
    if not text:
        raise RuntimeError("La IA no devolvió respuesta")
    return json.loads(text)


def evaluate(api_key: str, slides: list[dict], model: str,
             rubric_text: str = "", rubric_source: str = "",
             examples: list[dict] | None = None,
             on_progress: Callable | None = None) -> dict[str, Any]:
    """Evalúa con la cadena de modelos: reintentos 2s ante 429/503 y salto al siguiente."""
    target = model if model in VALID_MODEL_IDS else DEFAULT_MODEL
    cadena = [target] + [m for m in VALID_MODEL_IDS if m != target]

    parts: list[dict] = [{"text": build_prompt(rubric_text, rubric_source, examples)}]
    for ex in examples or []:
        parts.append({"text": f'\n--- PRESENTACIÓN DE REFERENCIA: "{ex.get("label") or ex.get("name","")}" ({ex.get("name","")}) ---'})
        for s in ex.get("slides", []):
            parts.append({"inlineData": {"data": s["base64"], "mimeType": s["mimeType"]}})
    parts.append({"text": "\n--- PRESENTACIÓN A EVALUAR ---"})
    for s in slides:
        parts.append({"inlineData": {"data": s["base64"], "mimeType": s["mimeType"]}})

    intentos = []
    for m in cadena:
        for att in range(1, 3):
            if on_progress:
                on_progress(f"Probando {m} (intento {att}/2)…")
            try:
                res = _call_model(api_key, m, parts)
                res["model"] = m
                return res
            except Exception as e:
                code = getattr(e, "code", None)
                intentos.append(f"{m} (intento {att}): " + (f"HTTP {code}" if code else str(e)))
                if code in (401, 403):
                    raise RuntimeError("API key inválida o sin permisos.") from e
                if _is_transient(e) and att < 2:
                    if on_progress:
                        on_progress(f"{m} saturado. Reintentando en 2 s…")
                    time.sleep(2)
                else:
                    break
    raise RuntimeError("Fallaron todos los modelos. " + " | ".join(intentos))
