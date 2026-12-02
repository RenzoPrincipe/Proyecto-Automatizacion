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
- Esperar que Meta apruebe el acceso a Llama 3.2 (solicitado el 2026-12-02, estado PENDING en
  https://huggingface.co/settings/gated-repos). Token de lectura `autoland-colab` creado; Renzo debe renovarlo
  ("Invalidate and refresh") y guardarlo en los Secretos de Colab como `HF_TOKEN`.
- Entrenar con `notebooks/entrenar_colab.ipynb` (Colab, GPU T4), que clona el repo público de GitHub.
- Instalar Ollama en la PC, registrar el GGUF y poner `LLM_BACKEND=ollama`; luego `python scripts/verificar_produccion.py`
  debe decir LISTO.

## En curso
- (vacío)

## Pendientes conocidos (backlog)
- [ ] Entrenar el modelo (Llama 3.2 3B + QLoRA) en Colab — `notebooks/entrenar_colab.ipynb`.
- [ ] Evaluar con 50–100 mensajes reales escritos a mano (los datos simulados dan métricas optimistas).
- [ ] Corregir el README: dice 52 pruebas (son 62) y el ejemplo de instalación usa una ruta de otra PC.
- [ ] Limpiar los ~100 avisos de `ruff check` (no bloquean).
- [ ] Entregables del curso en `docs/*.docx` (4 capas con elementos LCEL, grafo, LangSmith, Deep Agents).
- [ ] Despliegue en AWS (plan en `infra/aws/README.md`).

## Hecho
- [x] 2026-12-02 · Repo subido a GitHub (`main`), sin `docs/*.docx`, `docs/*.pdf` ni `SESIONES/` (también quitados del historial; siguen en local).
- [x] 2026-12-02 · Dependencias instaladas en `.venv` (torch 2.15 CPU, transformers 5.25, peft 0.22, chroma, sentence-transformers).
- [x] 2026-12-02 · Cabezas calibradas entrenadas (`models/heads/`) e índice Chroma construido (55 fragmentos).
- [x] 2026-12-02 · Modo producción: `src/autoland/produccion.py`, `scripts/verificar_produccion.py`, `/health` con componentes, `AUTOLAND_ENTORNO`.
- [x] 2026-12-02 · Cuaderno `notebooks/entrenar_colab.ipynb` (QLoRA en T4 → adaptador + GGUF a Drive).
- [x] 2026-12-02 · Pruebas herméticas (`conftest.py` fija DECISION_BACKEND=reglas y desarrollo) + `tests/test_produccion.py`.
- [x] 2026-12-01 · `CONTEXTO_PROYECTO.md` (contexto completo para otra IA).
- [x] 2026-12-01 · `CLAUDE.md` mejorado (comandos de una prueba, flujo de un mensaje, estado del entorno).
- [x] 2026-12-01 · Repositorio git inicializado y conectado a GitHub; `.gitignore` ampliado.
- [x] Antes de 2026-12-01 · AG-01, AG-02, supervisor híbrido, Deep Agent, LCEL, RAG, MCP, gobierno, API; 57 pruebas en verde.

## Decisiones
- 2026-12-02 · El material del curso (`docs/*.docx`, `docs/*.pdf`, `SESIONES/`) no se versiona: tiene datos del grupo y material del docente.
- 2026-12-02 · Entrenar en Google Colab (la PC no tiene GPU NVIDIA) y servir el modelo en CPU como GGUF con Ollama
  (transformers en CPU float32 es demasiado lento para un Ryzen 3).
- 2026-12-02 · "Listo para producción" = `AUTOLAND_ENTORNO=produccion` bloquea el arranque si un componente usa respaldo;
  los respaldos por llamada (with_fallbacks/reglas/plantillas) se mantienen por la convención 3.
- 2026-12-01 · Se trabaja con `LLM_BACKEND=mock` en esta PC hasta tener el modelo entrenado (desde 2026-12-02 el RAG ya usa Chroma).
- 2026-12-01 · Un solo Deep Agent (analista virtual, `/investigar`); AG-01/AG-02 siguen el BPMN de forma determinista.
- 2026-12-01 · Seguimiento del trabajo en este archivo + memoria de Claude + un commit por tarea.

## Estado de las pruebas
- Última corrida: 2026-12-02 · 62 passed (`.\.venv\Scripts\python.exe -m pytest -q`).
