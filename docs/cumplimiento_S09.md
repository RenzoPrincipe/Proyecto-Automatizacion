# Cumplimiento de la Sesión 09 — Sistemas multiagentes con LangChain

Mapa de cada concepto de `docs/S09 Sistemas multiagentes con LangChai_-1.pdf` a su implementación en Autoland
y a la prueba que lo verifica (`python -m pytest -q`, sin GPU).

## Capa 1 · LangChain Core y LCEL (diap. 5, 12–22)

| Concepto (diapositiva) | Implementación | Prueba |
|---|---|---|
| ChatModel unificado e intercambiable (12, 14, 19) | `llm/__init__.py` · `get_llm()`: Llama 3.2 local (hf) · `ChatOllama` · `ChatOpenAI` (endpoint) · mock | toda la suite (mock) |
| `ChatPromptTemplate` con rol de sistema (16, 19) | `llm/cadenas.py` · `plantilla(system)` = `[SystemMessage, ("human", "{entrada}")]`; `knowledge/rag.py` · `prompt_rag()` | `test_plantilla_conserva_el_formato_de_entrenamiento` |
| LCEL `prompt \| llm \| parser` (13, 15, 16) | `llm/cadenas.py` · `cadena_texto`, `cadena_json`, `cadena_estructurada`; todos los agentes llaman al LLM por estas cadenas | `test_cadena_lcel_runnable_invoke_batch_stream` |
| `StrOutputParser` / parser JSON (13, 19) | `StrOutputParser() \| RunnableLambda(extraer_json)` | `test_salida_estructurada_tolerante` |
| `invoke` / `batch` / `stream` (15, 17) | `ask`, `ask_lote` (`.batch`), `ask_stream` (`.stream`); `scripts/eval_model.py` evalúa con `.batch`; el chat usa `grafo.stream` | `test_cadena_lcel_runnable_invoke_batch_stream`, `test_streaming_sse` |
| Salida estructurada con Pydantic (5, 18) | `llm/esquemas.py` (ConsultaReserva, SolicitudCredito, DocumentoExtraido, AlternativaPropuesta, EntidadPropuesta, Veredicto) · `with_structured_output(method="json_schema")` en Ollama/endpoint y parser + `model_validate` en los demás | `test_salida_estructurada_tolerante`, `test_el_llm_propone_y_las_reglas_validan` |
| Respaldo ante fallos | `.with_fallbacks([...])` en cada cadena: si el LLM falla, devuelve vacío y el agente usa reglas/plantillas | `test_with_fallbacks_si_el_llm_falla` |
| `@tool` con firma tipada y docstring (20) | `tools/registry.py` · `crm_precio`, `crm_disponibilidad`, `crm_inventario`, `politicas_buscar` (+ documentos/entidades) con `args_schema` Pydantic | `test_servidor_mcp_consultas_expone_las_herramientas_de_lectura` |
| Tool calling: decide → ejecutas → redacta (21) | `agents/consultor.py` · `ciclo_tool_calling`: `llm.bind_tools(...)`, `.tool_calls`, `ToolMessage`, reinvocación y guardián de argumentos; `LocalLlamaChat.bind_tools` usa el tool calling nativo de Llama 3.2. En el chat, `responder` elige las herramientas por reglas y el LLM redacta libre (el ciclo se activa con `consultor.tool_calling_llm`) | `test_asistente_en_el_chat`, `test_herramientas_elegidas_por_reglas`, `test_ciclo_tool_calling_y_guardian_de_hechos`, `test_parser_de_tool_calls_de_llama` |
| RAG: splitter → embeddings → vector store → retriever (22) | `knowledge/__init__.py` · `RecursiveCharacterTextSplitter`, `HuggingFaceEmbeddings`, `Chroma`, `as_retriever(k=4)`; `KeywordRetriever` es un `BaseRetriever` | `test_rag_fragmenta_y_cadena_con_passthrough` |
| RAG: `{context, question}` + `RunnablePassthrough` + "usa SOLO el contexto" (22) | `knowledge/rag.py` · `RunnableParallel(docs=retriever, pregunta=RunnablePassthrough()).assign(respuesta=prompt \| llm \| parser)` | `test_rag_fragmenta_y_cadena_con_passthrough` |

## Capa 2 · LangGraph (diap. 6–7, 23–29)

| Concepto | Implementación | Prueba |
|---|---|---|
| Estado `TypedDict` (25) | `graphs/state.py` · `Estado` (supervisor), `EstadoReserva`, `EstadoCredito` con reductores `Annotated[list, add]` | suites de reserva y crédito |
| Nodos que devuelven un parche (25) | cada nodo devuelve `Command(update=..., goto=...)` (un nodo por tarea BPMN) | suites de reserva y crédito |
| Aristas fijas y condicionales (25, 27) | `add_edge` (fan-in, START/END) y `add_conditional_edges("esperar", volver)` en cada subgrafo; `Command.goto` para el ruteo de negocio | suites de reserva y crédito |
| Ciclos con corte de seguridad (27) | esperas `esperar ⇄ nodo` con plazos del reloj; A7 con `reintentos_envio: 3`; consultor con `max_iteraciones: 3`; `recursion_limit: 100` | `test_corte_de_seguridad_del_ciclo`, `test_reintentos_agotados`, `test_recordatorio_y_vencimiento` |
| Checkpointing y `thread_id` (28) | `graphs/supervisor.py` · `checkpointer()`: `SqliteSaver` (local), `InMemorySaver`, `PostgresSaver` (AWS) por `CHECKPOINTER` | `test_checkpointer_configurable` |
| Time-travel / historial (28) | `/historial` → `get_state_history` del hilo y del subgrafo en espera | `test_historial_de_checkpoints` |
| HITL: pausar y reanudar (6, 29) | `interrupt()` en el nodo `esperar` + `Command(resume=...)` (forma actual de `interrupt_before`); el rol se valida con `politica.puede()` | `test_reserva_confirmada_con_descuento_aprobado`, `test_sin_entidad_elegible_requiere_analista` |
| El supervisor sobrescribe el estado con `update_state` (6) | `/corregir campo valor` → `update_state(config_del_subgrafo, Command(update=..., goto="esperar"))`; conserva la espera | `test_update_state_supervisor_corrige_y_el_flujo_sigue` |
| `app` compilada es Runnable: invoke / stream (26) | `chat.py` usa `grafo().stream(..., stream_mode="updates", subgraphs=True)`; API `POST /api/chat/stream` (SSE) | `test_streaming_sse` |

## Capa 3 · LangSmith (diap. 4, 8, 10)

| Concepto | Implementación | Prueba |
|---|---|---|
| Trazabilidad | `LANGSMITH_TRACING=true`: cada conversación se agrupa con `run_name`, `tags` y `metadata.thread_id` (`chat._cfg`); cada cadena tiene `run_name`; además, trazas propias con datos personales enmascarados (`governance/`) | — (requiere cuenta) |
| Feedback humano | `governance.registrar_feedback` → `Client().create_feedback` | `test_reserva_confirmada_con_descuento_aprobado` |
| Evaluación continua / LLM-as-judge | `governance/evaluacion.py` (`exactitud`, `juez_llm` con salida estructurada) · `scripts/eval_langsmith.py` (dataset `autoland-eval` + `langsmith.evaluate`; `--local` sin cuenta) | `test_evaluadores` |

## Capa 4 · Multiagente: patrón Supervisor (diap. 9–10)

| Concepto | Implementación | Prueba |
|---|---|---|
| Supervisor que delega en especialistas | `graphs/supervisor.py` · `orquestador` → `ag01` (AG-01), `ag02` (AG-02), `general` o `analista` | suites de reserva y crédito |
| Supervisor LLM: crea un plan, delega y sintetiza (diap. 9) | **Supervisor híbrido** en `graphs/supervisor.py`: `planificar()` (el LLM propone `PlanSupervisor` con salida estructurada; las reglas exigen evidencia de ambas intenciones) → `coordinador` ejecuta el plan en secuencia (reserva → crédito) y comparte el vehículo reservado con AG-02 → `sintesis` resume con guardián de hechos. Interruptor `supervisor.multi_intencion` en `policy.yaml` | `tests/test_supervisor_hibrido.py` |
| Aislamiento de contexto | AG-01 y AG-02 son **subgrafos** con estado privado; reciben solo `Entrada` y devuelven solo `Salida` (`graphs/state.py`) | `test_subgrafo_aisla_el_contexto` |
| Ejecución paralela | `Send` lanza en paralelo A1 por sede + A2 + acuse (AG-01) y A5 por documento + acuse (AG-02), con fan-in | `test_streaming_sse` (emite A1×4 sedes, A2 y acuse), `test_credito_aprobado` |
| Contexto compartido entre especialistas | `Salida.resultado` (AG-01 devuelve el vehículo reservado) → `Entrada.contexto` de AG-02, sin exponer el resto del estado privado | `test_multi_intencion_reserva_y_credito_del_mismo_vehiculo` |
| Deep Agent: planeación profunda, sistema de archivos virtual y subagentes (diap. 4, 10) | `agents/analista.py` · `create_deep_agent` (paquete `deepagents`) con `TodoListMiddleware` (`write_todos`), `StateBackend` (archivos en el estado, sin `execute` ni `delete`) y subagentes `datos-crm`, `auditor-decisiones`, `politicas` vía `task`; comando `/investigar` solo para el personal, en un hilo propio | `tests/test_analista.py` |
| MCP (diap. 10) | `mcp_servers/serve.py` (FastMCP: crm, documentos, entidades, **consultas**) · `tools/mcp_cliente.py` con `langchain-mcp-adapters` (`MCP_TOOLS=1`) | `test_cliente_mcp_carga_e_invoca_herramientas` |

## Decisiones de diseño (diferencias deliberadas con las diapositivas)

1. **Supervisor híbrido, no libre.** El LLM *propone* el plan y la síntesis, pero no decide solo:
   - Un mensaje con una intención se enruta con la capa de decisión calibrada (cabeza sklearn, puntuación de opciones
     con Llama 3.2 o reglas) y umbrales HITL: *una probabilidad nunca concede autorización* (CLAUDE.md, convención 2).
     Si la confianza es baja, el supervisor pregunta en vez de adivinar.
   - Un mensaje con dos intenciones solo activa el plan si las reglas encuentran evidencia de ambas (palabra clave +
     un dato concreto) y el LLM no lo contradice. Sin LLM manda la evidencia de reglas; ante desacuerdo se usa el
     camino de un solo especialista.
   - Las tareas corren en secuencia, no en paralelo: el chat atiende una espera a la vez y el crédito depende del
     vehículo reservado. Si la reserva no se concreta, el crédito no se inicia.
2. **El agente libre solo usa herramientas de lectura.** Las acciones con efecto (bloquear un vehículo, enviar un
   expediente) siguen el BPMN de forma determinista dentro de los subgrafos.
3. **Guardián de hechos.** Toda cifra que redacte el LLM debe venir de las herramientas o de la pregunta; si no,
   se descarta (`agents/consultor.respaldado`, `agents/conversacional._conserva`).
4. **Mismo formato en entrenamiento e inferencia.** Las plantillas LCEL reproducen exactamente `[system, user]` de
   `scripts/generate_data.py`; se eliminó el sufijo «Responde SOLO con un objeto JSON válido.» que antes se agregaba
   solo en inferencia y no existía en los datos de entrenamiento.
5. **El Deep Agent está fuera de los procesos BPMN.** AG-01 y AG-02 ya tienen su plan (el BPMN) y efectos reales,
   así que no planifican libremente. El Deep Agent es el *analista virtual* del personal: preguntas abiertas de
   gestión, solo lectura y cifras agregadas, guardián de hechos sobre el informe y respaldo determinista. Con
   `deepagents` 0.7 el planificador `write_todos` ya no viene por defecto: se agrega con `TodoListMiddleware`.
   Llama 3.2 3B no alcanza para planes largos; `ANALISTA_MODEL` / `ANALISTA_ENDPOINT_URL` asignan un modelo más
   capaz solo a este agente.
6. **Time-travel con reejecución** (volver a un checkpoint y relanzar) no se expone en el chat porque repetiría
   efectos externos (bloqueos en el CRM, envíos a entidades); `/historial` permite inspeccionar los checkpoints.
