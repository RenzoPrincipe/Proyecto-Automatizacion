# AGENTS.md — instrucciones para agentes de código (Claude Code, Codex y similares)

La guía técnica del proyecto está en `CLAUDE.md` (mapa del código, comandos y convenciones); léela antes de cambiar
algo. Este archivo define **cómo se trabaja**: el proyecto sigue el marco **SDD** (*Spec-Driven Development*).

## 1. Flujo SDD obligatorio

1. **Lee la constitución** (`docs/sdd/constitution.md`). Ningún cambio puede violarla; si una tarea la contradice,
   detente y avisa a la persona responsable.
2. **Ubica la especificación**: todo cambio de comportamiento debe corresponder a un criterio de aceptación (`CHAT-xx`,
   `RES-xx`, `CRE-xx`, `ROB-xx`, `DA-xx`, `NF-xx`…) de `docs/sdd/iteracion-N/spec.md`. Si no existe, **propón primero el
   cambio a la especificación** y espera la revisión humana; no programes comportamiento sin especificar.
3. **Sigue el plan y las tareas** (`plan.md`, `tasks.md`): una tarea a la vez, con su prueba.
4. **Valida con evidencia**: pruebas en verde y, si tocaste el chat o los flujos, la batería de robustez y el simulador.
   Registra resultados y hallazgos en `validacion.md` (con cifras medidas, no impresiones).
5. **Revisión humana**: constitución, especificación, plan y tareas los aprueba una persona; anota la aprobación en
   `docs/sdd/README.md`. Tú no marcas como aprobado lo que no aprobó una persona.

## 2. Reglas técnicas esenciales
- Pruebas: `python -m pytest -q` (sin GPU; usan `LLM_BACKEND=mock`). Toda funcionalidad nueva lleva prueba; un caso que
  falle en la vida real se agrega como escenario (`governance/conversaciones.py`) o regresión (`tests/casos_regresion.json`).
- **No cambies los prompts de tareas entrenadas** (`src/autoland/llm/prompts.py`: intención, extracción, alternativa,
  entidad, mensajes) ni el formato de entrada de `scripts/generate_data.py` sin regenerar datos y reentrenar.
- Umbrales y permisos viven en `configs/policy.yaml`, nunca en prompts. El LLM propone; las reglas validan.
- Un nodo por tarea BPMN; las esperas usan el nodo `esperar` y admiten desvíos (`graphs/desvio.py`).
- Los agentes libres solo tienen herramientas de lectura; ningún dato cruza concesionarias (tenants).

## 3. Qué no hacer
- No subas ni compartas `.env`, `models/`, `data/runtime/`, el material del curso (`docs/*.docx`, `docs/*.pdf`,
  `SESIONES/`) ni las notas `puntos y apuntes.txt`.
- No reemplaces el reloj de plazos por `sleep`.
- No hagas `push` sin confirmación de una persona (el repositorio es público).

Entrenamiento del modelo en una PC con GPU NVIDIA: `docs/prompt_entrenamiento_gpu.md`; sin GPU: `notebooks/entrenar_colab.ipynb`.
