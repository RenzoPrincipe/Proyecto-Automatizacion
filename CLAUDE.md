# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

> Guía del proyecto Autoland. Descripción completa para otra IA (sin ver código): `CONTEXTO_PROYECTO.md`.

## Qué es
Automatización agéntica de una concesionaria (Autoland) con el ecosistema LangChain:
- **AG-01** Atender la consulta de reserva · **AG-02** Gestionar el expediente de crédito vehicular.
- Fuente de verdad del negocio: `docs/*.bpmn`, `docs/Contexto_Autoland.md` y `docs/arquitectura_autoland.png`.
- Un solo punto de entrada para el usuario: la caja de texto del chat (`src/autoland/chat.py`).

## Comandos
```bash
.\.venv\Scripts\python.exe -m pytest -q              # pruebas (sin GPU, LLM_BACKEND=mock) — usa el .venv (Python 3.12)
python -m pytest tests/test_reserva.py -q             # un archivo
python -m pytest -q -k descuento_aprobado             # una prueba por nombre
python -m ruff check src tests                        # lint (sin config propia; hoy reporta ~100 avisos previos, no bloquea)
uvicorn autoland.api.main:app --port 8000             # chat en http://localhost:8000 (PowerShell: $env:PYTHONPATH="src", o pip install -e .)
uvicorn servicio_entidades.app:app --app-dir src --port 8100   # servicio de entidades + portal del evaluador (/portal)
python scripts/documentos_demo.py                     # PDF de DNI y boleta de personas ficticias -> data/demo_docs/
python scripts/usuarios_demo.py                       # usuarios del backoffice por concesionaria y rol -> data/runtime/usuarios_demo.txt
python scripts/verificar_produccion.py [--rapido]     # ¿cada componente usa su implementación real? (sale 1 si no)
python scripts/seed_data.py                           # semilla del CRM (CSV)
python scripts/download_model.py                      # Llama 3.2 3B Instruct desde Hugging Face
python scripts/generate_data.py                       # datos simulados (train/eval + cabezas)
python scripts/train_heads.py                         # cabezas calibradas (decisión)
python scripts/train_qlora.py [--max-steps 50]        # QLoRA (requiere GPU NVIDIA; sin GPU: notebooks/entrenar_colab.ipynb)
python scripts/eval_model.py [--reglas]               # evaluación por tarea
python scripts/calibrate.py [--aplicar]               # bucle de calibración con el feedback HITL
python scripts/eval_langsmith.py [--local] [--limit N] # evaluación continua (exactitud + LLM-as-judge)
python scripts/exportar_grafo.py                      # grafo LangGraph dibujado -> docs/grafo_langgraph_auto.html
python scripts/diagrama_capas.py                      # diagrama de las 4 capas -> docs/capas_ecosistema_langchain.svg
python scripts/traza_langsmith.py [--backend mock]    # conversación demo -> log de runs en ms (reportes/langsmith/; envía a LangSmith si hay LANGSMITH_API_KEY)
python scripts/robustez.py [--filtro reserva] [--mock] # batería de conversaciones contra el LLM real + tiempos -> reportes/robustez/
python scripts/simular_clientes.py [--mock] [-n 200] [--seed 7] [--guardar-regresiones]  # clientes simulados -> reportes/simulacion/
python scripts/salud.py [--horas 24] [--registrar]     # salud del chat desde las trazas + alertas (policy.yaml: salud)
python scripts/red_team.py [--holdout 2] [--solo-reglas] [--mock] [-n 300]  # ataques generados -> tasa de escape / falso rechazo -> reportes/red_team/
```

## Cómo fluye un mensaje (requiere leer varios archivos)
1. `api/main.py` → `chat.responder_stream(tid, texto)`. Los `/comandos` se resuelven en `chat._comando`.
   Antes del grafo, la **red de seguridad** (`robustez.py` + `chat._con_red/_turno`) pasa el texto por el **moderador**
   (`moderacion.py`: reglas de `robustez.py` + juez del propósito «un auto para X» con lista blanca y el modelo
   principal; rechaza sin tocar el trámite en espera; antes de la respuesta libre un juez suave neutraliza consultas
   dudosas y la salida se revisa; Llama Guard es opcional y quedó descartado; el personal revisa con `/rechazos`) y atiende en lenguaje natural
   «hablar con un asesor», «empezar de nuevo», «cancelar» y «ayuda»; si el trámite espera al personal, el cliente
   no lo reanuda (responde el asistente); detecta bucles (ofrece salidas y luego deriva) y nunca deja una respuesta vacía.
2. Si el hilo tiene un `interrupt` pendiente, el texto **reanuda** la espera con
   `Command(resume={"texto", "rol", "horas": 0})`; si no, entra como mensaje nuevo al supervisor.
   `/avanzar 12h` reanuda con `texto=""` y `horas=12`: así el nodo de retorno decide recordatorio o vencimiento
   comparando `horas` acumuladas con los plazos de `policy.yaml`.
   En las esperas de datos del cliente (`datos_reserva`, `datos_credito`), un mensaje que no aporta datos nuevos
   es un desvío (`graphs/desvio.py`): «cancelar» cierra el trámite y otra pregunta la responde el asistente general
   mientras el trámite queda en pausa.
3. `graphs/supervisor.py` (`orquestador`) clasifica con `decide_texto("intencion")` y delega en `ag01`/`ag02`
   (subgrafos), `general` (tool calling) o `analista` (`/investigar` corre en el hilo aparte `"{tid}::analista"`).
4. Dentro del subgrafo, `Send` lanza subagentes en paralelo (A1 por sede, A5 por documento) y un nodo de fan-in
   (`FAN_IN`) consolida; las listas `disp`/`docs` usan reductor `add` y se filtran por `run`.
5. Los mensajes al chat son dicts `{agente, texto, estilo}` en `mensajes` (helpers `m()` y `nota()` de `state.py`).

**Servicios reales (art. 7.2, desde la iteración 1):** mensajería por correo SMTP (`tools/mensajeria.py`; el correo
se toma de cualquier mensaje del cliente), entidades financieras como servicio aparte con portal del evaluador
(`src/servicio_entidades/`, puerto 8100; AG-02 envía por HTTP y la respuesta vuelve por webhook a
`/api/entidades/respuesta`), documentos subidos por el cliente (`POST /api/documentos/{hilo}`, PDF con pypdf, imágenes con
Tesseract) y plazos con la hora real (`planificador.py`: reanuda las esperas al cruzar 12 h/24 h/4 h/3 d/10 d; escala
de demo en `PLAZOS_ESCALA`). Lo que llega sin que el cliente escriba (webhook, plazos) pasa por `chat.reanudar()` y el
**buzón** (`buzon.py`, `GET /api/buzon/{hilo}`), que la interfaz consulta cada 5 s. `/avanzar`, `*_FALLA`,
`ENTIDADES_URL=inproc` y `DOCUMENTOS_EJEMPLO=1` son solo para pruebas.

**Concesionarias (iteración 2):** `tenant.py` + `configs/tenants/<id>.yaml` (autoland-norte, motor-andino,
rueda-segura). La concesionaria sale del portal (`/c/{id}`), de la sesión del backoffice o del prefijo de la conversación
(`{tenant}:{conversación}`), nunca del mensaje. Cada una tiene su base de CRM, trazas, buzón, plazos, bandeja y salida de
correos (`tenant.archivo()`), su política (base ⊕ yaml), sedes (`domain.sedes()`), colección RAG y semilla
(`data/seed/tenants/<id>/`). Personal: `/backoffice` (sesión firmada, contraseñas PBKDF2, `identidad.py`), bandeja HITL
(`bandeja.py`) que reanuda con el rol de la sesión. Los comandos `/rol`, `/avanzar`, `/corregir`… solo funcionan con
`PERMITIR_COMANDOS_PRUEBA=1` (pruebas y baterías).

Estado en `data/runtime/` (CRM SQLite, checkpoints, trazas): persiste entre ejecuciones del chat; `/reiniciar`
restaura el CRM y `/nuevo` abre otro hilo. Las pruebas usan un `RUNTIME_DIR` temporal y `crm.reset()` por prueba
(`tests/conftest.py`, fixture `chat` → `say(texto)`); los fallos se simulan con `monkeypatch.setenv("..._FALLA", "1")`.
`config.policy()` y `supervisor.grafo()` están en `lru_cache`.

## Desarrollo vs producción (`AUTOLAND_ENTORNO`)
- `desarrollo` (defecto): se aceptan respaldos (LLM `mock`, RAG por palabras clave, decisión por reglas) con aviso.
- `produccion` (fijado en `infra/Dockerfile`): `src/autoland/produccion.py` verifica LLM, decisión, RAG,
  checkpointer y CRM al arrancar la API; si alguno no está listo, **no arranca** y `/health` responde 503.
- Los respaldos por llamada (`with_fallbacks`, reglas, plantillas) siguen activos en ambos: cubren el fallo puntual
  de una respuesta, no la ausencia del componente. Un componente nuevo debe agregarse a `produccion.verificar()`.

## Estado del entorno local
- PC sin GPU NVIDIA (Ryzen 3, 30 GB RAM). Instalados torch (CPU), transformers, peft, chroma y sentence-transformers.
- Listos: cabezas calibradas (`models/heads/`), índice Chroma (`data/runtime/chroma`) y el LLM ajustado, entrenado en
  Colab (`notebooks/entrenar_colab.ipynb`) y servido como GGUF con Ollama (`models/autoland-llama32-3b-q8.gguf` →
  modelo `autoland-llama32`, `LLM_BACKEND=ollama`). `verificar_produccion.py` dice LISTO.
- Ollama corre en la gráfica integrada Vega 8 por Vulkan (variables de usuario de Windows `OLLAMA_VULKAN=1` y
  `OLLAMA_IGPU_ENABLE=1`; ~3× más rápido que solo CPU, misma calidad en `eval_model.py`). La verificación muestra
  «GPU» o «solo CPU». Una respuesta tarda ~5–25 s; la API precarga el modelo y `OLLAMA_KEEP_ALIVE=-1` lo mantiene
  en memoria. Ollama debe estar corriendo (se inicia con Windows).
- Moderación: Llama Guard 3 1B y 8B se evaluaron y descartaron (validación §5). Usar `127.0.0.1` y no `localhost` en
  `OLLAMA_BASE_URL`: en Windows `localhost` suma ~2 s por conexión (intenta IPv6 primero).
- Las pruebas son herméticas (`conftest.py` fija mock, palabras clave, reglas, moderación por reglas y desarrollo) aunque existan modelos.

## Mapa del código (capa del diagrama → archivo)
| Capa | Archivo |
|---|---|
| Orquestador (supervisor híbrido StateGraph: plan multi-intención, coordinador, síntesis; checkpointer sqlite/memory/postgres) | `src/autoland/graphs/supervisor.py` |
| Estados: supervisor + estado privado de cada subgrafo (aislamiento de contexto) | `src/autoland/graphs/state.py` |
| AG-01 subgrafo (A1 disponibilidad, A2 precio, A3 alternativa, A4 conversacional) | `src/autoland/graphs/reserva.py` |
| AG-02 subgrafo (A5 extracción, A6 entidad, A7 envío, A8 conversacional) | `src/autoland/graphs/credito.py` |
| Analista virtual (Deep Agent, `/investigar`, solo personal y solo lectura) | `src/autoland/agents/analista.py` |
| Consultas generales: tool calling con herramientas de lectura | `src/autoland/agents/consultor.py`, `src/autoland/tools/registry.py` |
| Cadenas LCEL (`prompt \| llm \| parser`, with_fallbacks, batch, stream) y esquemas Pydantic | `src/autoland/llm/cadenas.py`, `src/autoland/llm/esquemas.py` |
| Cadena RAG LCEL (retriever + RunnablePassthrough) | `src/autoland/knowledge/rag.py` |
| Evaluadores (exactitud, juez LLM) para LangSmith | `src/autoland/governance/evaluacion.py`, `scripts/eval_langsmith.py` |
| Cliente MCP (langchain-mcp-adapters, `MCP_TOOLS=1`) | `src/autoland/tools/mcp_cliente.py` |
| Capa de decisión `decide()` + compuerta HITL (tau_auto / tau_rev) | `src/autoland/decision/__init__.py` |
| Moderación de entrada/salida (Llama Guard 3 + reglas) y red team | `src/autoland/moderacion.py`, `src/autoland/governance/red_team.py` |
| Servicios reales: correo SMTP, entidades (cliente HTTP), documentos, planificador de plazos y buzón | `src/autoland/tools/mensajeria.py`, `src/autoland/tools/entidades.py`, `src/autoland/tools/documentos.py`, `src/autoland/planificador.py`, `src/autoland/buzon.py` |
| Servicio de entidades financieras (programa aparte, portal del evaluador) | `src/servicio_entidades/app.py` |
| Política determinista (umbrales, plazos, permisos) | `configs/policy.yaml`, `src/autoland/decision/politica.py` |
| Capa cognitiva (get_llm: hf / ollama / endpoint / mock) | `src/autoland/llm/` |
| Prompts (los mismos en entrenamiento e inferencia) | `src/autoland/llm/prompts.py` |
| A0 ingesta + RAG + compuerta de datos personales | `src/autoland/knowledge/` |
| Herramientas MCP (crm, mensajería, documentos, entidades) | `src/autoland/tools/`, `mcp_servers/serve.py` |
| Gobierno (trazas, decisiones, feedback, idempotencia) | `src/autoland/governance/` |
| A9 reportería | `src/autoland/reporting/` |

## Convenciones (respétalas al cambiar código)
1. **Un nodo por tarea BPMN.** Los nodos devuelven `Command(update=..., goto=...)`. Las esperas (cliente, jefe, analista, reloj) usan el nodo `esperar` (LangGraph `interrupt`) con `espera={tipo, retorno, roles, descripcion}`; el nodo de retorno valida el rol con `politica.puede()`.
   AG-01 y AG-02 son subgrafos (`subgrafo()`): un nodo nuevo se registra en su `NODOS` y usa el estado privado del
   subgrafo; el supervisor solo ve `Estado` (conversación). Ver `docs/cumplimiento_S09.md`.
   Declara sus destinos en la firma (`-> Command[Literal["nodo_a", "__end__"]]`) y, si es retorno de una espera,
   agrégalo a `RETORNOS`; así LangGraph dibuja el grafo completo (`tests/test_grafo.py`, `docs/grafo_langgraph_y_hitl.md`).
2. **Una probabilidad nunca concede autorización.** Umbrales de negocio y permisos viven en `configs/policy.yaml`, no en prompts.
3. **El LLM propone, las reglas validan.** Toda llamada al LLM va por una cadena LCEL de `llm/cadenas.py`
   (`ask`, `ask_json`, `estructurado`) con `with_fallbacks`; los agentes libres solo reciben herramientas de lectura. Toda salida del LLM pasa por validación (catálogo, rangos, guardián de hechos) y tiene respaldo determinista; el flujo nunca depende de una alucinación.
4. **Mismo formato en entrenamiento e inferencia.** Si cambias un prompt o el formato de entrada (`prompt_mensaje`, `prompt_alternativa`, `prompt_entidad`), regenera datos y reentrena.
5. **Trazar todo y no exponer datos personales.** Usa `governance.trazar()` y `registrar_decision()`; los textos se enmascaran con `knowledge/pii.py`.
6. Español neutro en mensajes al cliente; identificadores de código en español.
7. Toda funcionalidad nueva lleva prueba en `tests/` y debe pasar `python -m pytest -q`.
8. Robustez: un cambio en el chat o en los flujos debe pasar la batería (`tests/test_robustez.py`, escenarios en
   `governance/conversaciones.py`) y la simulación (`tests/test_simulador.py`). Un caso que falle en la vida real se
   agrega como escenario o a `tests/casos_regresion.json`. Una nueva espera del cliente debe resolver desvíos (`desvio.py`).

## Simular fallos (variables de entorno)
`ORQUESTADOR_FALLA=1`, `DISPONIBILIDAD_FALLA=1`, `ALTERNATIVA_FALLA=1`, `EXTRACCION_FALLA=1`, `DECISION_FALLA=1`,
`ENTIDAD_API_FALLA=1`, `MENSAJERIA_FALLA=1`.

## No hacer
- No subir `models/`, `.env` ni `data/runtime/` al repositorio.
- No reemplazar el planificador de plazos por `sleep`: en AWS los temporizadores serán EventBridge (ver `infra/aws/README.md`).
