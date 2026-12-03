# Deep Agents en Autoland (DA-05 … DA-10)

> Qué agentes hay, cuál es un Deep Agent y por qué, cómo funcionan sus 4 pilares (S11), dónde planifica, dónde vive su
> memoria de estado y con qué frenos trabaja. Cada afirmación apunta al código.

## 1. Inventario de agentes

| Agente | Tipo | Qué hace | Herramientas / efectos | Quién lo usa |
|---|---|---|---|---|
| **Supervisor** (`graphs/supervisor.py`) | StateGraph híbrido (determinista + LLM con validación) | Clasifica la intención, arma el plan multi-intención, delega y sintetiza | Ninguna herramienta propia; enruta a subgrafos | Todo mensaje |
| **AG-01** · reserva (`graphs/reserva.py`) | Subgrafo determinista fiel al BPMN | Contrato, disponibilidad, precio, bloqueo, descuento, propuesta, plazos | CRM (escritura controlada por nodos) | Cliente; jefe (HITL) |
| ↳ A1 Disponibilidad · A2 Precio | Sub-agentes en paralelo (`Send`, uno por sede) | Consultan inventario y precio | CRM (lectura) | AG-01 |
| ↳ A3 Alternativa · A4 Conversacional | Cadenas LCEL con validación | Proponen alternativa / redactan mensajes | Ninguna (el nodo valida) | AG-01 |
| **AG-02** · crédito (`graphs/credito.py`) | Subgrafo determinista fiel al BPMN | Contrato, idempotencia, expediente, documentos, entidad, envío, plazos | CRM, servicio de entidades | Cliente; analista (HITL) |
| ↳ A5 Extracción | Sub-agentes en paralelo (`Send`, uno por documento) | Leen y validan cada documento (PDF/OCR + LLM) | Documentos (lectura) | AG-02 |
| ↳ A6 Entidad · A7 Envío · A8 Conversacional | Cadena de decisión calibrada / servicio / LCEL | Elige entidad, envía con reintentos, redacta | Servicio de entidades | AG-02 |
| **Asistente de consultas** (`agents/consultor.py`) | Agente con herramientas de lectura (elegidas por reglas) + LLM que redacta | Responde preguntas generales con datos del CRM y RAG | Solo lectura | Cliente |
| **Jueces de moderación** (`moderacion.py`) | Cadenas LCEL de clasificación (SI/NO) | Propósito del vehículo y capa suave | Ninguna | Todo mensaje |
| **Analista virtual** (`agents/analista.py`) | **Deep Agent** (`deepagents` 0.7.32 sobre LangGraph) | Investiga preguntas abiertas de gestión: planifica, delega, guarda artefactos e informa | Solo lectura y cifras agregadas | Personal (`permisos.investigar`) desde el backoffice |
| ↳ `datos-crm` · `auditor-decisiones` · `politicas` | Sub-agentes del Deep Agent (contexto propio) | Cifras del CRM · decisiones/feedback/trazas · políticas (RAG) | Sus propias herramientas de lectura | Analista virtual |

**Por qué AG-01, AG-02 y el supervisor no son Deep Agents.** Ejecutan procesos con **efectos** (bloquear una unidad,
enviar un expediente, aprobar un descuento) que deben seguir el BPMN paso a paso, esperar a personas (HITL) y cumplir
plazos. Un agente que planifica libremente podría saltarse una compuerta o un plazo; por eso son grafos deterministas
donde el LLM solo propone y las reglas validan (constitución, arts. 2 y 3). El Deep Agent se reserva para el trabajo
**abierto y de solo lectura**: investigar y explicar.

## 2. El Analista virtual

```
                        Personal (backoffice · /api/bo/analista)
                                         │  «¿cómo van las reservas por sede?»  (rol con permiso «investigar»)
                                         ▼
   supervisor · nodo «analista»  ──  hilo  {concesionaria}:bo-{usuario}::analista   (checkpointer del supervisor)
                                         │  deep.investigar(pregunta)  → entrada delimitada <consulta>…</consulta>
                                         ▼
          ┌──────────────────── Deep Agent «analista_virtual» (create_deep_agent) ────────────────────┐
          │ estado del grafo:  messages · todos (PLAN) · files (MEMORIA: /datos/*.md, /informe.md)     │
          │ herramientas: write_todos · task · ls/read_file/write_file/edit_file/glob/grep · crm_resumen │
          │      │ task                                                                                │
          │      ├──► datos-crm            consultas_agrupadas · expedientes_agrupados ·              │
          │      │                         inventario_agrupado · crm_resumen                          │
          │      ├──► auditor-decisiones   decisiones_resumen · feedback_resumen · trazas_eventos     │
          │      └──► politicas            politicas_buscar (RAG de la concesionaria)                 │
          │ frenos: recursion_limit · presupuesto de tokens · bucle · profundidad 1 · terminación      │
          └─────────────────────────────────────────────────────────────────────────────────────────┘
                                         │  informe del agente  ──►  guardián de hechos (toda cifra de una herramienta)
                                         ▼
                      informe verificado  o  informe determinista (terminación)
```

### Sub-agentes del Analista virtual

El Analista delega con la herramienta `task` en tres sub-agentes definidos en `analista.construir()` (lista
`subagentes`). Cada uno tiene su propio prompt (`SUB_DATOS_CRM`, `SUB_AUDITOR` y `SUB_POLITICAS` en `llm/prompts.py`), solo las herramientas de su especialidad y un
contexto limpio que se descarta al devolver el resultado.

| Sub-agente | Para qué se usa | Herramientas (todas de lectura) | Qué devuelve |
|---|---|---|---|
| `datos-crm` | Cifras de consultas de reserva, expedientes de crédito e inventario | `consultas_agrupadas` (por sede, estado, modelo o canal) · `expedientes_agrupados` (por estado, entidad, modelo o plazo) · `inventario_agrupado` (por sede, segmento, estado o modelo) · `crm_resumen` (panorama y últimas alertas enmascaradas) | Resumen breve con las cifras exactas y su fuente |
| `auditor-decisiones` | Decisiones automáticas frente a revisión humana, feedback HITL y trazas | `decisiones_resumen` (por tipo y ruta, con p promedio) · `feedback_resumen` (tasa de acierto del modelo en las compuertas HITL) · `trazas_eventos` (eventos más frecuentes por proceso y nodo, sin su contenido) | Cuántas decisiones fueron automáticas, cuántas pasaron a revisión, la tasa de acierto y los eventos frecuentes |
| `politicas` | Reglas comerciales y de crédito vigentes de la concesionaria | `politicas_buscar` (RAG sobre la colección de la concesionaria) | Las reglas que aplican, citadas textualmente |

Reglas comunes a los tres:
- **Solo lectura y cifras agregadas:** ninguna herramienta escribe ni devuelve DNI o nombres. Los campos para agrupar
  salen de una lista blanca (`Literal` de Pydantic), nunca de texto libre del modelo.
- **Archivos virtuales** compartidos con el agente principal (`ls`, `read_file`, `write_file`, `edit_file`, `glob`,
  `grep`; sin `execute` ni `delete`), en `estado["files"]`.
- **No delegan:** un `task` dentro de un sub-agente lo corta el freno 3 (profundidad 1).
- **Solo su concesionaria:** leen la base y la colección RAG del tenant del contexto (DA-10).
- **Toda cifra pasa por el guardián:** el informe final solo se acepta si sus cifras salen de estas herramientas.

El agente principal tiene además `crm_resumen` para una vista rápida sin delegar.

## 3. Los 4 pilares, con evidencia

| Pilar (S11) | Cómo está implementado | Dónde está |
|---|---|---|
| **Planificación** — «el plan vive en el estado» | `TodoListMiddleware` da la herramienta `write_todos`; el plan queda en la clave **`todos` del estado del grafo del agente** y se actualiza paso a paso. `investigar()` lo lee de `salida["todos"]`. | `analista.construir()` (middleware), `investigar()` |
| **Sub-agentes** — contexto limpio | `create_deep_agent(subagents=[…])` agrega la herramienta `task`; cada delegación crea una conversación **nueva** que solo recibe la descripción de la tarea y las herramientas de ese sub-agente; devuelve un resultado y su contexto se descarta. | `analista.construir()` (`subagentes`) |
| **Memoria** — los artefactos salen del contexto | **De trabajo:** `FilesystemMiddleware` + `StateBackend` guardan archivos virtuales en la clave **`files` del estado del grafo** (no tocan el disco; sin `execute` ni `delete`). **De conversación:** el nodo `analista` del supervisor corre en el hilo `{conversación}::analista`, que el **checkpointer** del supervisor persiste (mensajes y desenlace). | `ARCHIVOS_PERMITIDOS`, `_archivos()`; `supervisor.analista` |
| **Instrucciones** — rol, criterios, cuándo delegar | `prompts.ANALISTA_V1` (iteración 1) y `prompts.ANALISTA_V2` (12 bloques); prompts propios de cada sub-agente. El que se usa lo decide `[analista.prompt]` según la medición (DA-09). | `llm/prompts.py`, `analista.prompt_activo()` |

**Dónde planifica:** dentro del Deep Agent, en su primera llamada (`write_todos`), y el plan vive en `estado["todos"]`.
**Dónde trabaja la memoria de estado:** `estado["files"]` del grafo del agente durante la investigación; la conversación
con el personal queda en el checkpointer del supervisor (hilo `::analista`).

## 4. Frenos (DA-07)

| Freno | Valor | Implementación | Prueba |
|---|---|---|---|
| 1 · Máximo de pasos | `[analista.max_pasos]` = 60 | `recursion_limit` del grafo | `test_freno_1_max_pasos_entrega_el_informe_determinista` |
| 2 · Presupuesto de tokens | `[analista.max_tokens]` = 40 000 por ejecución | `_Frenos.on_llm_end` suma `usage_metadata` y corta | `test_freno_2_presupuesto_de_tokens` |
| 2b · Gasto sin avance | misma herramienta y argumentos 3 veces | `_Frenos.on_tool_start` → `BucleDeHerramientas` | `test_freno_bucle_de_herramientas_repetidas` |
| 3 · Profundidad de delegación | `[analista.max_profundidad]` = 1 | `_Frenos` sigue la cadena de ejecuciones: un `task` dentro de otro se corta | `test_freno_3_un_subagente_no_delega` |
| 4 · Política de terminación | — | El agente corre en *stream*: si un freno corta, se usa el último estado; se entrega el informe del agente **solo si sus cifras están respaldadas**; si no, el informe determinista. La parada queda trazada (`freno`). | `test_freno_4_…`, pruebas 1–3 |

## 5. Lo que se encontró con el modelo real (Llama 3.2 3B ajustado, Ollama en la Vega 8)
- La ventana de contexto por defecto de Ollama (4 096 tokens) no alcanzaba para el prompt base de `deepagents` más
  herramientas: el agente fallaba siempre y respondía el informe determinista. Se amplió a 16 384 (`OLLAMA_NUM_CTX`).
- Con ventana suficiente, el agente **sí planifica y delega** (llama a `datos-crm`), pero el sub-agente de 3B entra en un
  **bucle** repitiendo la misma consulta hasta agotar el presupuesto: exactamente la divergencia que S11 advierte. Los
  frenos lo cortan y la terminación entrega el informe determinista (siempre correcto).
- Medición v1 vs v2: ver `docs/sdd/iteracion-2/validacion.md` (DA-09).

## 6. Aislamiento (DA-10)
Las herramientas del analista leen el CRM y las trazas de la concesionaria del contexto (base propia por tenant) y
`politicas_buscar` su colección RAG. Prueba: `test_aislamiento.py::test_reportes_y_analista_solo_ven_su_concesionaria`.
