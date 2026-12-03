# SlideJudge — Evaluador de Presentaciones con IA (LAMB)

Migración de `cce087/evaluador-presentaciones-ia` a la plantilla `lamb-tool-template`:
**Python 3.12 + FastAPI + Jinja2 + SQLite + LTI 1.1**.

## Funciones (todas las del original)

- Subida de **PDF** (cada página se renderiza a imagen JPEG, máx. 30) y **PPTX** (imágenes incrustadas en `ppt/media/`, orden determinista).
- Evaluación **multimodal** con Gemini: análisis de diapositivas como imágenes.
- **4 criterios** cualitativos: Estructura, Diseño visual, Claridad del texto y Dominio del tema. **Sin notas numéricas** (no condicionar al profesor).
- **Valoración global** (Correcto / Mejorable / Incompleta) + resumen + feedback por diapositiva (título, fortalezas, mejoras).
- **Rúbrica opcional** (pegar o subir TXT/PDF) que ajusta el feedback a esos criterios.
- **Presentaciones de referencia** opcionales (múltiples) para comparar como estándar de años anteriores.
- Cadena de **5 modelos Gemini** con **2 intentos**, reintento de **2 s** ante 429/503 y salto al siguiente.
- Imprimir/PDF, tema claro/oscuro y base LTI 1.1.

## Estructura

| Módulo | Contenido |
|--------|-----------|
| `app/tools/slides.py` | Procesamiento PDF/PPTX/TXT y modelos |
| `app/tools/evaluate.py` | Prompt, esquema, multimodal y cadena de modelos |
| `app/routers/tools.py` | Rutas `/demo/*` y `/tools/*` |

## Puesta en marcha

```bash
pip install pymupdf
cp .env.example .env
set -a; . .env; set +a
uvicorn app.main:app --host 127.0.0.1 --port 8080
```

Prueba sin LMS: `http://localhost:8080/demo/slidejudge`. Requiere API key de Gemini.

## Licencia

GPL-3.0 (plantilla LAMB).
