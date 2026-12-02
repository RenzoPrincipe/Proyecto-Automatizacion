# PLAN DE TRABAJO — Autoland

> Bitácora viva del trabajo. **Léela al empezar cada sesión** y actualízala al terminar cada tarea
> (estado, decisiones y siguiente paso). Contexto completo del proyecto: `CONTEXTO_PROYECTO.md`; convenciones: `CLAUDE.md`.

Repositorio: https://github.com/RenzoPrincipe/Proyecto-Automatizacion (público — no subir `.env`, `models/`, `data/runtime/`).

## Cómo usar este archivo
- Estados: `[ ]` pendiente · `[~]` en curso · `[x]` hecho · `[-]` descartado (con motivo).
- Cada tarea terminada: marcarla, anotar la fecha y, si aplica, el commit.
- Las decisiones van en la sección **Decisiones** con fecha y motivo (no se re-discuten sin un motivo nuevo).
- Antes de cerrar una sesión: llenar **Próximo paso**.

## Próximo paso
- Esperar el siguiente encargo del equipo.

## En curso
- (vacío)

## Pendientes conocidos (backlog)
- [ ] Entrenar el modelo (Llama 3.2 3B + QLoRA) en una PC con GPU — guía: `docs/prompt_entrenamiento_gpu.md`.
- [ ] Entrenar las cabezas calibradas (`scripts/train_heads.py`) y construir el índice Chroma (`scripts/ingest_knowledge.py`).
- [ ] Instalar en `.venv` las dependencias del modelo real (`torch`, `transformers`, `peft`, `accelerate`,
      `langchain-huggingface`, `langchain-chroma`, `sentence-transformers`) si se va a usar `LLM_BACKEND=hf`.
- [ ] Evaluar con 50–100 mensajes reales escritos a mano (los datos simulados dan métricas optimistas).
- [ ] Corregir el README: dice 52 pruebas (son 57) y el ejemplo de instalación usa una ruta de otra PC.
- [ ] Limpiar los ~100 avisos de `ruff check` (no bloquean).
- [ ] Entregables del curso en `docs/*.docx` (4 capas con elementos LCEL, grafo, LangSmith, Deep Agents).
- [ ] Despliegue en AWS (plan en `infra/aws/README.md`).

## Hecho
- [x] 2026-12-01 · `CONTEXTO_PROYECTO.md` (contexto completo para otra IA).
- [x] 2026-12-01 · `CLAUDE.md` mejorado (comandos de una prueba, flujo de un mensaje, estado del entorno).
- [x] 2026-12-01 · Repositorio git inicializado y conectado a GitHub; `.gitignore` ampliado.
- [x] Antes de 2026-12-01 · AG-01, AG-02, supervisor híbrido, Deep Agent, LCEL, RAG, MCP, gobierno, API; 57 pruebas en verde.

## Decisiones
- 2026-12-01 · Se trabaja con `LLM_BACKEND=mock` y `RAG_BACKEND=keyword` en esta PC (sin GPU ni modelo).
- 2026-12-01 · Un solo Deep Agent (analista virtual, `/investigar`); AG-01/AG-02 siguen el BPMN de forma determinista.
- 2026-12-01 · Seguimiento del trabajo en este archivo + memoria de Claude + un commit por tarea.

## Estado de las pruebas
- Última corrida: 2026-12-01 · 57 passed (`.\.venv\Scripts\python.exe -m pytest -q`).
