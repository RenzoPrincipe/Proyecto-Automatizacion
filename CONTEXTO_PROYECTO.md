# CONTEXTO_PROYECTO — Autoland

> Documento para que otra IA entienda el proyecto **sin abrir el código**. Estado al 2026-12-02.
> Proyecto académico (curso «Automatización de procesos de negocios», sesiones 09–10 sobre LangChain/LangGraph).
> No contiene claves ni el contenido de `.env`.

---

## 1. Qué hace el sistema y para qué proceso

**Autoland** es una concesionaria de autos ficticia del norte del Perú (sedes Trujillo, Chiclayo, Piura y Lima).
El sistema automatiza con agentes de IA dos procesos críticos, modelados como BPMN 2.0 TO-BE en `docs/*.bpmn`:

| Id | Proceso | De … a … |
|---|---|---|
| **AG-01** | Atender la consulta de reserva | del primer contacto del cliente a la reserva confirmada (o liberada) |
| **AG-02** | Gestionar el expediente de crédito vehicular | del pedido de financiamiento a la respuesta de la entidad financiera |

Las personas intervienen solo en excepciones y decisiones de riesgo (**HITL**, *human in the loop*):
el **jefe de ventas** autoriza descuentos > 5 %, el **asesor** resuelve disponibilidad/alternativas a mano y
el **analista de créditos** corrige datos y valida decisiones críticas.

**Un solo punto de entrada:** una caja de texto estilo chat (FastAPI + HTML). El cliente conversa; el personal
interviene en el mismo chat cambiando de rol (`/rol jefe`). No hay formularios. Los plazos reales (12 h, 24 h,
3 días, 10 días) se simulan con un reloj (`/avanzar 12h`).

Funciones extra además de los dos procesos BPMN:
- **Consultas generales** («hola», «¿horario de atención?», «¿qué me recomiendas?»): el LLM conversa libremente con datos reales que traen herramientas de solo lectura elegidas por reglas + RAG, y un guardián valida cifras y modelos.
- **Robustez**: red de seguridad del chat (`robustez.py`: «hablar con un asesor», «empezar de nuevo», «cancelar», «ayuda», detector de bucles, sin respuestas vacías), desvíos en las esperas de datos (`graphs/desvio.py`), batería de conversaciones con invariantes (`governance/conversaciones.py`), simulador de clientes (`governance/simulador.py`) y salud conversacional con alertas (`reporting.salud_conversacional`, `/salud`).
- **Analista virtual** (Deep Agent) para el personal: `/investigar <pregunta de gestión>`, solo lectura.
- **A9 Reportería** (`/reporte`) y **gobierno** (trazas, decisiones, feedback HITL, idempotencia).

Principios del negocio que el código respeta siempre:
1. **Una probabilidad nunca concede autorización** (umbrales y permisos viven en `configs/policy.yaml`).
2. **El LLM propone, las reglas validan** (catálogo, rangos, guardián de hechos; siempre hay respaldo determinista).
3. **No exponer datos personales** (Ley peruana 29733: se enmascaran DNI, teléfonos, correos antes de trazar/indexar).
4. **Trazar todo**.

Fuentes de verdad del negocio: `docs/Contexto_Autoland.md`, los dos `docs/*.bpmn` y `docs/arquitectura_autoland.png`.

---

## 2. Árbol de carpetas (archivos importantes)

```
autoland/
├── CLAUDE.md                     Guía para Claude Code: mapa capa→archivo, comandos y convenciones (léela antes de cambiar código)
├── AGENTS.md                     Resumen de reglas para otros agentes de código (Codex, etc.)
├── README.md                     Instalación, guion de demostración y arquitectura
├── CONTEXTO_PROYECTO.md          Este documento
├── pyproject.toml                Paquete `autoland` 0.1.0 (src layout), Python ≥3.11, config de pytest
├── requirements.txt              Dependencias de ejecución
├── requirements-train.txt        Dependencias extra para QLoRA (GPU)
├── .env.example                  Plantilla de variables de entorno (sin secretos)
├── .gitignore                    Excluye .venv, .env, models/, data/runtime/, data/sim/*.jsonl|csv
├── .claude/commands/             Comandos de Claude Code: /entrenar, /nuevo-nodo, /probar-flujo
├── .vscode/                      Intérprete, configuraciones de depuración (chat, chat mock, entrenamiento) y tareas 1→7
├── configs/
│   ├── policy.yaml               POLÍTICA determinista: umbrales de negocio, plazos, τ HITL, permisos por rol
│   └── training.yaml             Hiperparámetros QLoRA y tamaños de datos simulados
├── data/
│   ├── seed/inventario.csv       35 vehículos (vin AL000xx, modelo, marca, segmento, año, condición, color, sede, estado)
│   ├── seed/precios.csv          36 precios (18 modelos × nuevo/seminuevo, USD y PEN)
│   ├── seed/entidades.csv        4 entidades financieras con sus criterios
│   ├── knowledge/                catalogo.md, faq.md, politicas.md → corpus del RAG
│   ├── sample_docs/              DNI y boletas de ejemplo en texto (simulan salida OCR): *_ana, *_luis, dni_rosa
│   ├── sim/                      Datos simulados generados: train.jsonl (3230), eval.jsonl (440), heads_*.csv
│   └── runtime/                  (no se versiona) crm.sqlite, trazas.sqlite, checkpoints.sqlite, outbox.jsonl
├── docs/
│   ├── Contexto_Autoland.md      Descripción del negocio derivada de los BPMN (actores, flujos, excepciones, tareas del modelo)
│   ├── *_TO-BE_Agentico.bpmn     Los dos procesos BPMN TO-BE
│   ├── arquitectura_autoland.png Diagrama de arquitectura de referencia
│   ├── cumplimiento_S09.md       Mapa concepto de la sesión 09 → archivo → prueba, y decisiones de diseño
│   ├── grafo_langgraph_y_hitl.md Grafos en Mermaid (supervisor, AG-01, AG-02) con los puntos HITL
│   ├── grafo_langgraph*.html     Grafo dibujado (manual y automático con get_graph().draw_mermaid())
│   ├── capas_ecosistema_langchain.svg/png  Diagrama de las 4 capas (LCEL, LangGraph, LangSmith, multiagente)
│   ├── prompt_entrenamiento_gpu.md         Guion paso a paso para que un agente entrene el modelo en una PC con GPU
│   └── *.docx / *.pdf            Material del curso (enunciados del laboratorio y diapositivas S09)
├── infra/
│   ├── Dockerfile, docker-compose.yml      Contenedor de la app (ensayo local)
│   └── aws/README.md             Plan de migración a AWS capa por capa
├── mcp_servers/serve.py          Servidores MCP reales (FastMCP): crm | documentos | entidades | consultas
├── models/                       (no se versiona) base/ Llama, adapters/ QLoRA, merged/, heads/ — hoy solo README.md
├── reportes/langsmith/           Trazas de conversaciones demo (json + log en ms)
├── scripts/                      Semilla, descarga del modelo, datos, entrenamiento, evaluación, calibración, diagramas
├── src/autoland/                 Código de la aplicación (detalle en §5)
└── tests/                        62 pruebas sin GPU (LLM_BACKEND=mock)
```

### `src/autoland/` archivo por archivo

| Archivo | Qué contiene |
|---|---|
| `chat.py` | Motor del chat: decide si un mensaje inicia un flujo o reanuda una espera (`Command(resume=...)`), procesa comandos `/…`, streaming |
| `api/main.py` | FastAPI: `GET /` (interfaz), `POST /api/chat`, `POST /api/chat/stream` (SSE), `GET /health` |
| `api/static/index.html` | Interfaz de una sola caja de texto |
| `config.py` | Lectura de `.env` (`env`, `env_bool`, `settings`) y `policy()` (carga `policy.yaml`) |
| `domain.py` | Catálogo ficticio: 4 sedes, 18 modelos con precio USD, condiciones (seminuevo = 78 %), 4 entidades, tipo de cambio 3.75 |
| `textutil.py` | `norm()` normaliza texto (minúsculas, sin tildes) |
| `graphs/supervisor.py` | Orquestador: StateGraph del supervisor híbrido + checkpointer |
| `graphs/state.py` | Estados TypedDict (supervisor y privados de cada subgrafo), nodo genérico `esperar` (interrupt) |
| `graphs/reserva.py` | Subgrafo AG-01 (un nodo por tarea BPMN) |
| `graphs/credito.py` | Subgrafo AG-02 (un nodo por tarea BPMN) |
| `agents/extraccion.py` | Extracción de consulta, solicitud y documentos: LLM con esquema Pydantic + reglas regex de respaldo |
| `agents/decision_agentes.py` | A3 (alternativa) y A6 (entidad): puntajes deterministas → probabilidad; LLM solo redacta el motivo |
| `agents/conversacional.py` | A4/A8: redacta los 13 tipos de mensaje con LLM + guardián de hechos; si falla, plantilla |
| `agents/consultor.py` | Asistente de consultas generales: herramientas por reglas + respuesta libre del LLM (`prompts.ASISTENTE`) con guardián de cifras y modelos; ciclo de tool calling (`bind_tools`, guardián de argumentos) opcional |
| `agents/analista.py` | Analista virtual: Deep Agent (`deepagents`) con subagentes y herramientas de lectura agregada |
| `decision/__init__.py` | Capa de decisión: `Decision`, `decide_texto`, `decide_puntajes`, `decide_booleano`, `ruta()` (compuerta HITL) |
| `decision/heads.py` | Cabezas calibradas sklearn (TF-IDF + regresión logística + calibración) cargadas de `models/heads/*.joblib` |
| `decision/rules.py` | Clasificador por palabras clave (último respaldo) |
| `decision/politica.py` | `puede(rol, accion)`, `descuento_requiere_jefe`, `cuota_mensual`, `elegibles`, `puntajes_entidad` |
| `llm/__init__.py` | `get_llm()` según `LLM_BACKEND`: hf / ollama / endpoint / mock |
| `llm/cadenas.py` | Cadenas LCEL: `ask`, `ask_json`, `estructurado`, `ask_lote` (batch), `ask_stream`, todas con `with_fallbacks` |
| `llm/esquemas.py` | Esquemas Pydantic tolerantes de las salidas del LLM |
| `llm/prompts.py` | Prompts de sistema (idénticos en entrenamiento e inferencia) |
| `llm/local_llama.py` | `LocalLlamaChat`: Llama 3.2 3B + adaptador QLoRA como ChatModel; `score_options()`; parser de tool calls de Llama |
| `llm/mock.py` | `MockChat`: backend sin modelo para pruebas; emite tool calls por reglas |
| `knowledge/__init__.py` | A0 ingesta: fragmenta, embeddings HF, Chroma, `KeywordRetriever` de respaldo, `buscar()` |
| `knowledge/rag.py` | Cadena RAG LCEL (`RunnableParallel` + `RunnablePassthrough` + `.assign`) |
| `knowledge/pii.py` | `enmascarar()` / `tiene_pii()` (Ley 29733) |
| `tools/crm.py` | "mcp-crm": CRM en SQLite sembrado desde CSV; bloqueo atómico, consultas, expedientes, alertas |
| `tools/mensajeria.py` | "mcp-mensajería": envío al chat + `outbox.jsonl`, 3 reintentos y alerta |
| `tools/documentos.py` | "mcp-documentos": lee `data/sample_docs`, detecta tipo, valida esquema por tipo |
| `tools/entidades.py` | "mcp-entidades": API simulada de entidades (envío y respuesta según criterios) |
| `tools/registry.py` | Herramientas LangChain `@tool` con `args_schema` Pydantic y permisos MCP por rol |
| `tools/mcp_cliente.py` | Cliente MCP con `langchain-mcp-adapters` (se activa con `MCP_TOOLS=1`) |
| `governance/__init__.py` | `trazar`, `registrar_decision`, `registrar_feedback` (y a LangSmith), `clave_idempotencia` |
| `governance/calibracion.py` | Brier, ECE, `sugerir_tau` |
| `governance/evaluacion.py` | Evaluadores `exactitud` y `juez_llm` (firma de LangSmith) |
| `reporting/__init__.py` | A9: `tablero()` (solo lectura) |
| `produccion.py` | Verificación de producción: estado real/degradado/error de LLM, decisión, RAG, checkpointer y CRM; bloquea el arranque con `AUTOLAND_ENTORNO=produccion` |

### `scripts/`

| Script | Qué hace |
|---|---|
| `seed_data.py` | Genera/recarga los CSV del CRM simulado |
| `download_model.py` | Descarga `meta-llama/Llama-3.2-3B-Instruct` a `models/base/` (requiere `HF_TOKEN` y licencia aceptada) |
| `generate_data.py` | Genera 3,670 ejemplos JSONL (88 % train / 12 % eval) + CSV de cabezas |
| `train_heads.py` | Entrena las cabezas calibradas (CPU, segundos) |
| `train_qlora.py` | QLoRA 4-bit con TRL (GPU NVIDIA); `--max-steps N` para prueba corta |
| `merge_adapter.py` | Fusiona el adaptador con el modelo base → `models/merged/` |
| `export_ollama.md`, `Modelfile` | Conversión a GGUF (llama.cpp) y registro en Ollama |
| `eval_model.py` | Métricas por tarea con `Runnable.batch`; `--reglas` compara contra las reglas |
| `eval_langsmith.py` | Dataset + experimento en LangSmith (exactitud + LLM-as-judge); `--local` sin cuenta |
| `calibrate.py` | Bucle de calibración con el feedback HITL; `--aplicar` reescribe los τ |
| `ingest_knowledge.py` | Construye el índice Chroma |
| `export_gsheets.py` | Publica el CRM en Google Sheets (opcional) |
| `exportar_grafo.py` | Dibuja el grafo LangGraph → `docs/grafo_langgraph_auto.html` |
| `diagrama_capas.py` | Diagrama de las 4 capas → `docs/capas_ecosistema_langchain.svg` |
| `traza_langsmith.py` | Ejecuta una conversación demo y guarda el log de runs en `reportes/langsmith/` |
| `verificar_produccion.py` | Reporte de componentes; sale con código 1 si alguno usa un respaldo |
| `../notebooks/entrenar_colab.ipynb` | Cuaderno de Google Colab (GPU T4 gratis): datos, QLoRA, evaluación, fusión y GGUF a Drive |

---

## 3. Tecnología

**Lenguaje:** Python 3.11/3.12 (el `.venv` local usa **Python 3.12.6**, Windows 10).

**Modelo:** **AutolandLLM = Llama 3.2 3B Instruct** (`meta-llama/Llama-3.2-3B-Instruct`, Hugging Face) ajustado con
**QLoRA** (r=16, alpha=32, dropout 0.05, todas las proyecciones de atención y MLP, 4-bit, 2 épocas, lr 2e-4,
batch 4 × grad_accum 4, max_seq_len 1024). Embeddings del RAG:
`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`. El analista virtual y el juez LLM pueden usar otro
modelo más capaz vía variables (`ANALISTA_MODEL`/`ANALISTA_ENDPOINT_URL`, `JUEZ_*`).

**Versiones instaladas en `.venv` (verificadas):**

| Paquete | Versión | Paquete | Versión |
|---|---|---|---|
| langchain-core | 1.7.5 | langgraph | 1.2.19 |
| langchain | 1.4.9 | langgraph-checkpoint | 4.3.1 |
| langchain-text-splitters | 1.1.3 | langgraph-checkpoint-sqlite | 3.1.3 |
| langchain-ollama | 1.1.0 | langgraph-prebuilt | 1.1.1 |
| langchain-openai | 1.7.4 | langsmith | 0.14.17 |
| langchain-mcp-adapters | 0.3.2 | deepagents | 0.7.32 |
| mcp | 1.30.0 | fastapi | 0.162.0 |
| uvicorn | 0.54.0 | pydantic | 2.14.2 |
| scikit-learn | 1.9.1 | numpy / pandas | 2.5.4 / 3.1.1 |
| pytest | 9.2.0 | httpx | 0.28.1 |

**Mínimos declarados en `requirements.txt`:** langchain-core≥0.3, langgraph≥0.4, langgraph-checkpoint-sqlite≥2.0,
langchain-huggingface≥0.1, langchain-ollama≥0.2, langchain-openai≥0.2, langsmith≥0.2, langchain-text-splitters≥0.3,
deepagents≥0.7,<1.0, transformers≥4.56, accelerate≥1.0, peft≥0.13, huggingface_hub≥0.26, sentencepiece,
langchain-chroma≥0.1, sentence-transformers≥3.0, scikit-learn≥1.4, numpy, pandas, fastapi≥0.110,
uvicorn[standard]≥0.29, pydantic≥2.6, pyyaml, python-dotenv, mcp≥1.2, langchain-mcp-adapters≥0.1, pytest, httpx.
`torch` se instala aparte con la versión CUDA de la GPU. Postgres (`langgraph-checkpoint-postgres`, `psycopg`) está
comentado (solo para AWS).

**Entrenamiento (`requirements-train.txt`):** bitsandbytes≥0.44, trl≥0.20, datasets≥3.0, peft≥0.13, accelerate≥1.0,
transformers≥4.56. Requiere GPU NVIDIA con ≥8 GB de VRAM.

**Almacenamiento:** SQLite (CRM, trazas, checkpoints), Chroma (vectores), CSV (semilla). En AWS: Postgres/pgvector.

---

## 4. Instalación y ejecución

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -U pip
pip install torch --index-url https://download.pytorch.org/whl/cu124   # solo si hay GPU; ajustar cuXXX
pip install -r requirements.txt
pip install -r requirements-train.txt        # solo para entrenar
pip install -e .
copy .env.example .env                       # completar HF_TOKEN solo si se va a descargar el modelo
```

Ejecución:

```powershell
python -m pytest -q                                   # 62 pruebas, sin GPU (fuerzan mock, palabras clave y reglas)
$env:PYTHONPATH="src"; uvicorn autoland.api.main:app --port 8000   # chat en http://localhost:8000
python scripts/seed_data.py                           # 1. CRM simulado
python scripts/download_model.py                      # 2. Llama 3.2 3B
python scripts/generate_data.py                       # 3. datos simulados
python scripts/train_heads.py                         # 4. cabezas calibradas
python scripts/train_qlora.py [--max-steps 30]        # 5. QLoRA (GPU)
python scripts/eval_model.py [--reglas]               # 6. evaluación por tarea
python scripts/ingest_knowledge.py                    # 7. índice RAG Chroma
python scripts/calibrate.py [--aplicar]               # calibración con feedback HITL
python scripts/eval_langsmith.py [--local] [--limit N]
python scripts/exportar_grafo.py
python scripts/diagrama_capas.py
python scripts/traza_langsmith.py [--backend mock]
python mcp_servers/serve.py crm|documentos|entidades|consultas   # servidores MCP reales
```

Sin GPU ni modelo: `LLM_BACKEND=mock` (agentes con reglas y plantillas) y `RAG_BACKEND=keyword`.

### Variables de entorno (solo nombres; valores en `.env`, que no se comparte)

| Variable | Valores / uso |
|---|---|
| `LLM_BACKEND` | `hf` (defecto en código) · `ollama` · `endpoint` · `mock` |
| `DECISION_BACKEND` | `auto` (cabeza → scoring Llama → reglas) · `head` · `llm` · reglas |
| `RAG_BACKEND` | `chroma` · `keyword` |
| `CRM_BACKEND` | `sqlite` |
| `CHECKPOINTER` | `sqlite` (defecto) · `memory` · `postgres` (+ `POSTGRES_URI`) |
| `MCP_TOOLS` | `1` = el consultor carga herramientas por MCP real |
| `HF_TOKEN`, `HF_MODEL_ID`, `BASE_MODEL_DIR`, `ADAPTER_DIR`, `MERGED_MODEL_DIR`, `LLM_MAX_NEW_TOKENS`, `LLM_LOAD_IN_4BIT` | Modelo local |
| `OLLAMA_MODEL`, `OLLAMA_BASE_URL` | Backend Ollama |
| `LLM_ENDPOINT_URL`, `LLM_ENDPOINT_MODEL`, `LLM_ENDPOINT_API_KEY` | Endpoint compatible OpenAI (vLLM/TGI) |
| `EMBEDDINGS_MODEL` | Modelo de embeddings |
| `GSHEETS_SPREADSHEET_ID`, `GOOGLE_APPLICATION_CREDENTIALS` | Exportar CRM a Google Sheets |
| `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT` | Trazas en LangSmith |
| `JUEZ_ENDPOINT_URL`, `JUEZ_MODEL`, `JUEZ_API_KEY` | Juez LLM de evaluación |
| `ANALISTA_MODEL`, `ANALISTA_ENDPOINT_URL`, `ANALISTA_ENDPOINT_MODEL`, `ANALISTA_API_KEY` | Modelo del Deep Agent |
| `RETRY_WAIT_SECONDS` | Espera entre reintentos (0.2 s en local; 5 min en producción) |
| `RUNTIME_DIR` | Carpeta de datos de ejecución (defecto `data/runtime`) |
| `AUTOLAND_ENTORNO` | `desarrollo` (acepta respaldos) · `produccion` (no arranca si algún componente usa un respaldo) |
| `ORQUESTADOR_FALLA`, `DISPONIBILIDAD_FALLA`, `ALTERNATIVA_FALLA`, `EXTRACCION_FALLA`, `DECISION_FALLA`, `ENTIDAD_API_FALLA`, `MENSAJERIA_FALLA` | `=1` simula la excepción BPMN correspondiente |

### Comandos del chat

`/rol cliente|asesor|jefe|analista` · `/avanzar 12h|3d` (reloj simulado) · `/canal whatsapp|llamada|visita` ·
`/estado` · `/trazas` · `/corregir campo valor` (update_state) · `/historial` (get_state_history) ·
`/investigar pregunta` (Deep Agent) · `/reporte` (A9) · `/docs` · `/nuevo` · `/reiniciar` · `/ayuda`.
Los documentos se "adjuntan" nombrándolos en el mensaje (`adjunto dni_ana.txt`) o pegando su texto.

---

## 5. Grafos, agentes, herramientas y esquemas

### 5.1 Supervisor (grafo padre) — `src/autoland/graphs/supervisor.py`

StateGraph `supervisor_autoland` sobre `Estado` (solo conversación). Nodos:

| Nodo | Función |
|---|---|
| `orquestador` | Clasifica la intención con `decide_texto("intencion")` + compuerta HITL; si hay dos intenciones llama a `planificar()`; enruta a `ag01`, `ag02`, `general`, `analista` o `END` (pide aclaración si la confianza es baja) |
| `ag01` / `ag02` | Subgrafos AG-01 y AG-02 (heredan el checkpointer) |
| `coordinador` | Recibe a cada especialista; ejecuta la siguiente tarea del plan y pasa el vehículo reservado (`contexto`) a AG-02; si la reserva no se concreta, no inicia el crédito |
| `sintesis` | Resume varias tareas (LLM + guardián de cifras) |
| `general` | Asistente libre con datos de herramientas, con respaldo RAG |
| `analista` | Analista virtual (Deep Agent) para `/investigar` |

`planificar()`: las reglas exigen evidencia de ambas intenciones (palabra clave + dato concreto); el LLM propone
`PlanSupervisor`; solo se ejecuta el plan `["reserva","credito"]` si `decide_booleano("multi_intencion")` da ruta
`auto` (τ_auto = 0.99). Se desactiva con `supervisor.multi_intencion: false`.
Checkpointer: `SqliteSaver` (`data/runtime/checkpoints.sqlite`), `InMemorySaver` o `PostgresSaver`; memoria por `thread_id`.

### 5.2 Estados — `src/autoland/graphs/state.py`

- `Estado` (supervisor): `mensajes` (reductor `add`), `entrada`, `previo`, `rol`, `canal`, `proceso`, `modo`,
  `desenlace`, `actual`, `plan`, `resultados`, `resultado`, `contexto`.
- `Entrada` (lo único que recibe un subgrafo): `entrada`, `previo`, `rol`, `canal`, `contexto`.
- `Salida` (lo único que devuelve): `mensajes`, `desenlace`, `resultado`.
- `EstadoAgente` (base privada): + `run`, `espera`, `evento`.
- `EstadoReserva`: + `consulta`, `reserva`, `precio_ref`, `disp` (lista con reductor, multi-instancia por sede).
- `EstadoCredito`: + `solicitud`, `expediente`, `docs` (lista con reductor, multi-instancia por documento).
- `esperar(st)`: nodo genérico que llama a `interrupt(st["espera"])`; `volver(st)` es la arista condicional que
  regresa a `espera["retorno"]`. `espera = {tipo, retorno, roles, accion, descripcion, horas…}`.

### 5.3 AG-01 Reserva — `src/autoland/graphs/reserva.py`

Flujo (un nodo por tarea BPMN; todos devuelven `Command(update, goto)` y declaran destinos en la firma):

`r_extraer` → `r_validar` (si faltan datos: espera al cliente) → `r_registrar` (CRM) → `r_orquestar`
(fallo → atención manual) → **en paralelo con `Send`**: `r_disp` ×4 sedes (A1, 30 s), `r_precio` (A2, RAG),
`r_acuse` (A4) → fan-in `r_consolidar` → si no hay stock `r_alternativa` (A3; fallo → `r_hitl_alt` asesor) ·
si A1 falla/timeout `r_hitl_disp` (asesor/jefe) → `r_bloquear` (bloqueo atómico; si otro lo reservó → fin) →
`r_descuento` (≤ 5 % automático; > 5 % → `r_hitl_desc`, jefe de ventas, recordatorio 4 h) → `r_propuesta` →
espera al cliente (recordatorio 12 h, vence 24 h) → `r_respuesta` (`decide_texto("confirmacion")`) →
`r_confirmar` (constancia + trazas) o `r_liberar`.
`RETORNOS = [r_extraer, r_hitl_disp, r_hitl_alt, r_hitl_desc, r_respuesta, __end__]`.

Desenlaces: Reserva confirmada · Reserva liberada · Sin stock ni alternativa · Reservado por otro cliente ·
En espera de datos · Derivado a atención manual.

### 5.4 AG-02 Crédito — `src/autoland/graphs/credito.py`

`c_extraer` → `c_validar` (faltan datos → espera) → `c_idempotencia` (duplicado → fin) → `c_vehiculo`
(no disponible → fin) → `c_registrar` (estado procesando) → `c_orquestar` (fallo → gestión manual) →
**en paralelo**: `c_doc` ×documento (A5, 3 min) + `c_acuse` (A8) → fan-in `c_consolidar` (fallo/timeout →
`c_hitl_datos`, analista) → `c_decidir` (A6 elige entidad; crítica — monto ≥ S/ 120,000 — o baja confianza o
sin entidad elegible → `c_hitl_dec`, analista) → `c_enviar` (A7, 3 reintentos; agotados → manual + alerta TI) →
`c_respuesta` (aprobada / rechazada / falta documento) → `c_doc_adicional` (espera 3 días, luego escala al asesor) ·
`c_espera_entidad` (10 días → seguimiento manual).
`RETORNOS = [c_extraer, c_hitl_datos, c_hitl_dec, c_espera_entidad, c_doc_adicional, __end__]`.

Desenlaces: Crédito aprobado · Rechazado · Duplicado · Vehículo no disponible · Espera de datos ·
Escalado al asesor · Seguimiento manual · Derivado a gestión manual.

### 5.5 Agentes

| Agente | Archivo | Detalle |
|---|---|---|
| A1 Disponibilidad, A2 Precio, A5 Extracción, A7 Envío (automatización) | nodos en `graphs/reserva.py`, `graphs/credito.py`; extracción en `agents/extraccion.py` | Deterministas sobre las herramientas; A5 = LLM con esquema + regex |
| A3 Alternativa, A6 Entidad (decisión) | `agents/decision_agentes.py` | Puntaje determinista (segmento/precio; criterios de entidad: ingreso mínimo, ratio de cuota, plazo, monto) → `decide_puntajes` → p; el LLM solo redacta el motivo |
| A4 / A8 Conversacional | `agents/conversacional.py` | 13 tipos de mensaje; guardián `_conserva` exige precios/códigos/entidad; si no, `plantilla()` |
| Consultor (consultas generales) | `agents/consultor.py` | `HERRAMIENTAS_LECTURA` elegidas por reglas, respuesta libre del LLM, guardián de cifras y modelos, respaldo determinista; ciclo `bind_tools` invocar→ejecutar→reinvocar (`max_iteraciones: 3`, `tool_calling_llm: false`) |
| Analista virtual (Deep Agent) | `agents/analista.py` | `create_deep_agent` + `TodoListMiddleware` (`write_todos`), archivos virtuales `StateBackend` (sin execute/delete), subagentes `datos-crm`, `auditor-decisiones`, `politicas`; herramientas agregadas (consultas/expedientes/inventario agrupados, resumen CRM, decisiones, feedback, trazas); informe de respaldo determinista si las cifras no están respaldadas; `max_pasos: 60` |
| A9 Reportería | `reporting/__init__.py` | `tablero()` solo lectura |

### 5.6 Herramientas

- **APIs Python ("servidores MCP" lógicos)** en `src/autoland/tools/`: `crm.py` (disponibilidad, precio,
  inventario, bloquear/liberar/marcar_reservado, consultas, expedientes, entidades, alerta, resumen),
  `mensajeria.py` (`enviar` con reintentos), `documentos.py` (`mencionados`, `leer`, `tipo_documento`,
  `validar_esquema`: dni→[dni,nombres,apellidos], boleta→[dni,ingreso_neto]), `entidades.py`
  (`enviar_expediente`, `consultar_respuesta`; "Crédito Pacífico" nunca responde para probar el plazo de 10 días).
- **Herramientas LangChain `@tool`** en `tools/registry.py`: `crm_disponibilidad`, `crm_precio`, `crm_inventario`,
  `politicas_buscar`, `documentos_leer`, `entidades_criterios`, `entidades_enviar`. Lectura:
  `HERRAMIENTAS_LECTURA = [politicas_buscar, crm_precio, crm_disponibilidad, crm_inventario]`.
- **MCP real** en `mcp_servers/serve.py` (FastMCP): `mcp-crm`, `mcp-documentos`, `mcp-entidades`, `mcp-consultas`
  (este último expone exactamente las herramientas de lectura). Cliente en `tools/mcp_cliente.py` (`MCP_TOOLS=1`).

### 5.7 Esquemas Pydantic — `src/autoland/llm/esquemas.py`

Todos heredan de `Tolerante` (un campo inválido se descarta a `None` en lugar de invalidar el objeto):

| Esquema | Campos | Uso |
|---|---|---|
| `ConsultaReserva` | modelo, sede, descuento_pct (0–100), canal (whatsapp/llamada/visita), condicion (nuevo/seminuevo) | AG-01 extracción |
| `SolicitudCredito` | nombre, dni (8 dígitos), ingreso_mensual (>0), modelo, cuota_inicial, plazo_meses (1–120), documentos | AG-02 extracción |
| `DocumentoExtraido` | tipo (dni/boleta/desconocido), dni, nombres, apellidos, empleador, ingreso_bruto, ingreso_neto, fecha_ingreso (dd/mm/aaaa) | A5 |
| `AlternativaPropuesta` | vin, modelo, motivo | A3 |
| `EntidadPropuesta` | entidad, motivo, confianza (0–1) | A6 |
| `PlanSupervisor` | tareas (lista de reserva/credito/otro), razon | Supervisor híbrido |
| `Veredicto` | puntaje (0–1), razon | Juez LLM |

`ConsultaReserva` y `SolicitudCredito` también validan `/corregir` en el chat.

### 5.8 Capa LCEL y decisión

- `llm/cadenas.py`: `plantilla(system)` = `[SystemMessage, ("human","{entrada}")]`; `cadena_texto`
  (`prompt | llm | StrOutputParser`), `cadena_json` (+ `RunnableLambda(extraer_json)`), `cadena_estructurada`
  (`with_structured_output(method="json_schema")` en ollama/endpoint; parser + `model_validate` en hf/mock).
  Todas con `.with_fallbacks` que devuelven vacío → el agente usa su respaldo.
- `decision/`: `Decision{tipo, opcion, p, distribucion, backend, ruta, evidencia}`. Ruta: `p ≥ τ_auto` → `auto`,
  `τ_rev ≤ p < τ_auto` → `revision` (humano), `p < τ_rev` → `escala`. Backends de texto: cabeza calibrada →
  `score_options` de Llama (solo `hf`) → reglas.

---

## 6. Configuración y datos de prueba

### `configs/policy.yaml` (valores actuales)

- **reserva:** umbral_descuento_pct 5 · descuento_max_pct 30 · plazo_respuesta_h 24 · recordatorio_cliente_h 12 ·
  recordatorio_jefe_h 4 · timeout_disponibilidad_s 30 · canales [whatsapp, llamada, visita].
- **credito:** timeout_extraccion_s 180 · espera_documento_dias 3 · espera_entidad_dias 10 · reintentos_envio 3 ·
  espera_reintento_min 5 · monto_critico 120000 (S/) · plazos_meses_validos [12,24,36,48,60,72] ·
  documentos_requeridos [dni, boleta].
- **supervisor.multi_intencion:** true · **consultor.max_iteraciones:** 3 · **analista.max_pasos:** 60 ·
  **reintentos_mensajes:** 3 intentos, 5 min.
- **umbrales (τ_auto / τ_rev):** intencion 0.70/0.45 · confirmacion 0.75/0.50 · aprobacion_humana 0.70/0.50 ·
  contrato_valido 0.99/0.50 · alternativa 0.60/0.35 · entidad 0.65/0.40 · evidencia_suficiente 0.80/0.50 ·
  multi_intencion 0.99/0.50.
- **permisos:** autorizar_descuento [jefe] · resolver_disponibilidad y proponer_alternativa [asesor, jefe] ·
  atencion_manual [asesor, jefe, analista] · corregir_datos, validar_decision_credito, envio_manual [analista] ·
  ver_reporte, corregir_estado, ver_historial, investigar [asesor, jefe, analista].

`configs/training.yaml`: tamaños por tarea (intención 900, extraer_consulta 700, extraer_solicitud 450,
extraer_documento 500, alternativa 300, entidad 300, 40 mensajes por tipo), eval_ratio 0.12, seed 42 y la
configuración LoRA/entrenamiento de §3.

### Datos (todos ficticios)

- **Catálogo** (`domain.py`): 18 modelos de Toyota, Hyundai, Kia, Nissan, Suzuki y Mazda (sedán, SUV, pickup,
  hatchback), USD 15,900–41,500; seminuevo = 78 % del precio; tipo de cambio 3.75.
- **Inventario:** 35 vehículos repartidos en 4 sedes (p. ej. *Mazda 3 en Lima* no tiene stock → prueba A3).
- **Entidades:** Banco Andino (ingreso mín. S/ 3,500, ratio 0.35, 11.9 %, 72 m, S/ 250k) · Financiera Norte
  (2,200; 0.40; 15.5 %; 60 m; 150k) · Caja Moche (1,800; 0.40; 17.9 %; 48 m; 90k) · Crédito Pacífico (2,800; 0.38;
  15.9 %; 60 m; 180k; **no responde**).
- **Documentos de ejemplo** (`data/sample_docs`): DNI y boleta de "Ana Torres" (caso aprobado), DNI y boleta de
  "Luis Quispe" (caso sin entidad elegible con un Frontier), DNI de "Rosa".
- **Datos de entrenamiento** (`data/sim`): formato JSONL `{tarea, prompt:[system,user], completion:[assistant]}`;
  canales y tonos mezclados (formal, coloquial, con faltas) y casos límite de los BPMN. CSV `texto,etiqueta` para
  las cabezas (intención 900, confirmación 600, aprobación 400 filas).
- **Pruebas** (`tests/`, 62): `test_produccion.py` (5), `test_reserva.py` (8), `test_credito.py` (7), `test_s09.py` (19, conceptos LCEL/
  LangGraph/LangSmith/MCP), `test_supervisor_hibrido.py` (6), `test_analista.py` (5), `test_unidades.py` (6),
  `test_grafo.py` (3), `test_traza_langsmith.py` (2), `test_api.py` (1). `conftest.py` fuerza `LLM_BACKEND=mock`,
  `RAG_BACKEND=keyword`, `RETRY_WAIT_SECONDS=0`, runtime temporal y CRM reiniciado por prueba.

Guiones de demostración (en el chat):
- *Reserva con HITL:* «Hola, quiero reservar un Tucson en Trujillo con 8% de descuento por whatsapp» → `/rol jefe` →
  «apruebo» → `/rol cliente` → `/avanzar 12h` → «sí, confirmo».
- *Crédito:* «Soy Ana Torres, DNI 45781236, gano 5680 soles, quiero crédito para un Corolla con inicial de 20000 a
  48 meses, adjunto dni_ana.txt» → la entidad pide la boleta → «aquí va boleta_ana.txt» → aprobado.
- *Multi-intención:* reserva + crédito del mismo Corolla en un mensaje → «sí, confirmo».

---

## 7. Estado: hecho, pendiente y errores conocidos

### Hecho
- AG-01 y AG-02 completos según los BPMN, incluidas todas las excepciones (variables `*_FALLA`), temporizadores
  simulados, paralelismo con `Send`, bloqueo atómico, idempotencia y reintentos.
- Supervisor híbrido multi-intención, subgrafos con estado aislado, HITL con `interrupt`/`Command(resume)` y
  validación de rol, `/corregir` (update_state) y `/historial` (get_state_history).
- Capa LCEL con fallbacks, salida estructurada, batch y stream; RAG LCEL; tool calling; Deep Agent; MCP real y cliente.
- Capa de decisión calibrada con compuerta HITL; bucle de calibración (Brier/ECE); evaluadores (exactitud + juez LLM).
- Gobierno: trazas con PII enmascarada, decisiones, feedback (también a LangSmith si hay cuenta).
- API + interfaz con streaming SSE; Docker; guía AWS; grafo exportado; diagrama de capas; trazas demo en `reportes/`.
- Scripts de todo el ciclo del modelo (datos, cabezas, QLoRA, fusión, GGUF/Ollama, evaluación).
- **Las 62 pruebas pasan** (`python -m pytest -q`, ~37 s, verificado el 2026-12-02).

- 2026-12-02: dependencias del modelo y RAG instaladas (torch CPU), cabezas calibradas entrenadas (exactitud 1.0,
  ECE ≤ 0.033 sobre datos simulados), índice Chroma construido (55 fragmentos), modo producción
  (`produccion.py`, `/health` con componentes) y cuaderno de Colab. 62 pruebas en verde.

### Falta
- **Entrenar el LLM (QLoRA)** con `notebooks/entrenar_colab.ipynb` (requiere cuenta de Hugging Face con la licencia de
  Llama 3.2 aceptada y un token propio) e instalarlo en la PC con Ollama (GGUF). Hasta entonces el LLM es el mock y
  `verificar_produccion.py` marca el componente `llm` como degradado.
- Evaluación con mensajes reales de clientes (50–100 escritos a mano): los datos simulados dan métricas optimistas.
- Despliegue en AWS (solo planificado en `infra/aws/README.md`): endpoint del modelo, Postgres/pgvector,
  EventBridge para los temporizadores reales, Textract, WhatsApp Business/SES.
- Integración real con Google Sheets (el CRM es SQLite; `export_gsheets.py` solo publica una vista).
- Entregables del curso en `docs/*.docx` (diagrama de las 4 capas con elementos LCEL, grafo, LangSmith y Deep Agents).

### Errores y limitaciones conocidos
- La PC del equipo no tiene GPU NVIDIA: `LLM_BACKEND=hf` corre en CPU en float32 (muy lento); por eso en CPU se usa
  Ollama con el GGUF. bitsandbytes (4 bits) solo funciona con CUDA.
- En desarrollo los respaldos (mock, palabras clave, reglas) siguen permitidos; solo `AUTOLAND_ENTORNO=produccion`
  los bloquea.
- `score_options` (probabilidad por log-verosimilitud) solo existe con `LLM_BACKEND=hf`; con Ollama/endpoint la
  decisión usa las cabezas o reglas.
- Llama 3.2 3B no alcanza para planes largos del Deep Agent: con él o con el mock se entrega el informe determinista.
- El checkpointer Postgres requiere instalar paquetes comentados en `requirements.txt`.
- El README dice "52 pruebas" (hay 62) y su ejemplo de instalación usa una ruta de otra máquina.
- La carpeta no es un repositorio git.
- `data/runtime/` conserva estado entre ejecuciones (CRM, checkpoints); usar `/reiniciar` o `/nuevo` para empezar limpio.

---

## 8. Decisiones de diseño

1. **Un nodo por tarea BPMN**, con `Command(update, goto)` y destinos declarados en la firma
   (`-> Command[Literal[...]]`) para que LangGraph dibuje el grafo completo (`tests/test_grafo.py` lo verifica).
2. **Esperas unificadas:** un único nodo `esperar` con `interrupt`; el nodo de retorno valida el rol con
   `politica.puede()`. Los plazos usan un reloj simulado (`/avanzar`), **nunca `sleep`**; en AWS serán EventBridge.
3. **Supervisor híbrido, no libre:** una intención → capa de decisión calibrada + umbrales HITL (si la confianza es
   baja, pregunta). Dos intenciones → solo si las reglas encuentran evidencia de ambas y el LLM no lo contradice.
   Las tareas corren **en secuencia** (el crédito financia el vehículo reservado; si la reserva no se concreta, no
   se inicia el crédito).
4. **Aislamiento de contexto:** AG-01 y AG-02 son subgrafos con estado privado; solo intercambian `Entrada`/`Salida`
   (el VIN reservado pasa por `contexto`, sin datos personales).
5. **Una probabilidad nunca concede autorización:** umbrales y permisos en `policy.yaml`, no en prompts.
6. **El LLM propone, las reglas validan:** esquemas tolerantes + validación contra catálogo/rangos + regex de
   respaldo; guardián de hechos en mensajes, consultas, síntesis e informes (toda cifra debe venir de herramientas
   o de la pregunta). El flujo nunca depende de una alucinación.
7. **Los agentes libres (consultor, Deep Agent) solo tienen herramientas de lectura**; los efectos (bloquear,
   enviar expedientes) los hacen los subgrafos de forma determinista.
8. **Deep Agent fuera de los procesos BPMN:** AG-01/AG-02 ya tienen su plan (el BPMN); el Deep Agent es el analista
   virtual del personal. En `deepagents` 0.7 `write_todos` se agrega con `TodoListMiddleware`.
9. **Mismo formato en entrenamiento e inferencia:** prompts en `llm/prompts.py` compartidos con
   `generate_data.py`; cambiar un prompt obliga a regenerar datos y reentrenar.
10. **Capas intercambiables por variable de entorno** (LLM, decisión, RAG, CRM, checkpointer, MCP) para pasar de
    local a AWS sin reescribir agentes; backend `mock` para pruebas sin GPU.
11. **Decisiones calibradas:** cabezas sklearn rápidas y deterministas con p calibrada; el feedback humano de cada
    compuerta se guarda como etiqueta para recalibrar los τ (Brier/ECE).
12. **Time-travel con reejecución no expuesto** en el chat (repetiría efectos externos); `/historial` solo inspecciona.
13. **Privacidad (Ley 29733):** PII enmascarada antes de trazar o indexar; `.env`, `models/` y `data/runtime/` no se versionan.
14. **Producción sin respaldos silenciosos:** con `AUTOLAND_ENTORNO=produccion` la API no arranca si un componente
    usa un respaldo; los respaldos por llamada se mantienen para fallos puntuales. Las pruebas son herméticas.
15. **Convenciones de código:** identificadores y mensajes en español neutro; toda funcionalidad nueva lleva prueba
    en `tests/` y debe pasar `python -m pytest -q`.
