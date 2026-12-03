# Plan técnico · Iteración 1 · v1

> Cómo se cumple `spec.md` respetando `constitution.md`. Mapa detallado del código: `CLAUDE.md`. Estado: v1 **aprobado** el
> 2026-12-02; incluidas D13–D16.

## 1. Arquitectura (4 capas del ecosistema LangChain)

| Capa | Rol | Implementación |
|---|---|---|
| **Orquestación** (LangGraph) | Supervisor híbrido + un subgrafo por proceso BPMN, con estado persistente, HITL por `interrupt` y paralelismo por `Send` | `graphs/supervisor.py`, `graphs/reserva.py` (AG-01), `graphs/credito.py` (AG-02), `graphs/desvio.py`, checkpointer SQLite |
| **Componentes** (LangChain) | Cadenas LCEL `prompt \| llm \| parser` con `with_fallbacks`, salida estructurada Pydantic, RAG, herramientas `@tool`, cliente/servidores MCP | `llm/cadenas.py`, `llm/esquemas.py`, `knowledge/rag.py`, `tools/registry.py`, `mcp_servers/` |
| **Cognición** | AutolandLLM = Llama 3.2 3B Instruct + QLoRA (entrenado en Colab T4), servido como GGUF Q8 en Ollama sobre la GPU integrada (Vulkan); cabezas calibradas para decisiones | `llm/__init__.py`, `models/heads/`, `scripts/train_qlora.py`, `notebooks/entrenar_colab.ipynb` |
| **Agentes avanzados** | Deep Agent «Analista virtual» (deepagents: plan, sub-agentes, archivos) | `agents/analista.py` |
| **Gobierno** | Trazas, decisiones, feedback, idempotencia, salud con alertas, PII enmascarada, evaluación, moderación y red team | `governance/`, `reporting/`, `knowledge/pii.py`, `moderacion.py`, `governance/red_team.py` |

## 2. Decisiones de diseño (y el principio que las justifica)

| # | Decisión | Principio |
|---|---|---|
| D1 | AG-01/AG-02 son grafos **deterministas** fieles al BPMN (un nodo por tarea); el LLM solo clasifica, extrae, sugiere y redacta | Const. art. 2 y 3 |
| D2 | Decisiones por **cabezas calibradas** (TF-IDF + regresión logística + calibración Platt) con compuerta `tau_auto`/`tau_rev` | Art. 1.2 |
| D3 | Esperas = nodo `esperar` con `interrupt`; reanudación con `Command(resume=…)`; plazos con un reloj del sistema | Art. 3 |
| D4 | Paralelismo de subagentes con `Send` (A1 por sede, A5 por documento) y fan-in con reductor | BPMN (subagentes en paralelo) |
| D5 | Supervisor híbrido: plan multi-intención (LLM + evidencia de reglas), coordinador y síntesis con guardián de hechos | Art. 2 |
| D6 | Asistente de consultas: las reglas eligen las herramientas de lectura y el LLM redacta libre; guardián de cifras y modelos | Art. 2.2–2.3 |
| D7 | Red de seguridad del chat (comandos universales, detector de bucles, respuestas nunca vacías) y desvíos en las esperas de datos | Art. 1.3 y 3.2 |
| D8 | Modo producción que no arranca con respaldos (`produccion.py`) | Art. 7.1 |
| D9 | Mismo prompt en entrenamiento e inferencia; la intención «consulta» vive solo en la cabeza y las reglas (el LLM no se reentrena) | Art. 6.3 |
| D10 | Modelo local en la GPU integrada (Vulkan) y siempre cargado: ~3× más rápido sin perder contexto ni calidad (medido) | Art. 6.2 |
| D11 | Moderación en capas sin modelo extra: reglas (ilícito, datos de terceros) + juez del **propósito** («un auto para X»: lista blanca o el modelo principal SI/NO) + capa suave antes de la respuesta libre + revisión de la salida. Llama Guard 3 (1B y 8B) evaluado y **descartado**: el 1B bloqueaba créditos legítimos y el 8B no cabe junto al modelo principal en la Vega | Art. 2.4 y 6.2 |
| D12 | Red team con conjuntos *holdout* (frases nunca usadas para ajustar) para medir si la defensa generaliza, además del catálogo | Art. 6.2 |
| D13 | **Correo real** con `smtplib` (SMTP con STARTTLS o SSL; cuenta del equipo con contraseña de aplicación en `.env`, nunca en el repositorio). El correo se toma de cualquier mensaje del cliente (por reglas, sin reentrenar) y vale para toda la conversación; el contrato de reserva y de crédito lo pide si falta. Toda salida queda en `outbox.jsonl`. Las pruebas sustituyen la conexión SMTP por un servidor falso | Art. 7.2 y 4.3 |
| D14 | **Servicio de entidades** = app FastAPI aparte (`src/servicio_entidades`, puerto 8100) con su propia base, token compartido y **portal del evaluador**; cada entidad evalúa en modo *automático* (su propio motor de reglas, como el pre-scoring de un banco) o *manual* (decide una persona en el portal). AG-02 envía por HTTP; la respuesta vuelve por *webhook* (`POST /api/entidades/respuesta`) y Autoland reanuda el hilo; lo que el cliente no vio en vivo llega por el **buzón** (`GET /api/buzon/{hilo}`) | Art. 7.2 y 3.1 |
| D15 | **Documentos** subidos por HTTP a `data/runtime/documentos/<hilo>/`; texto de PDF con `pypdf`; imágenes con Tesseract (instalación manual; sin él, HITL del analista) | Art. 7.2 y 2.1 |
| D16 | **Planificador de plazos** en la API: cada espera guarda su vencimiento; un hilo en segundo plano reanuda las vencidas con las horas transcurridas (en AWS: EventBridge). Escala de demo en la política | Art. 3.1 y 7.2 |

## 3. Datos

| Almacén | Contenido | Hoy | Iteración 2 |
|---|---|---|---|
| CRM | inventario, precios, entidades, consultas, expedientes, alertas | SQLite (`tools/crm.py`) | + `tenant_id`, backoffice web |
| Conocimiento | políticas, FAQ, catálogo | Chroma (55 fragmentos) | una colección por concesionaria |
| Estado de conversación | checkpoints de LangGraph por hilo | SQLite | hilo con prefijo de tenant |
| Gobierno | trazas, decisiones, feedback | SQLite (`trazas.sqlite`) + LangSmith (anonimizado) | + tenant |
| Política | umbrales, plazos, permisos, salud | `configs/policy.yaml` | base + sobrescritura por tenant |

## 4. Estrategia de validación
1. **Pruebas unitarias y de flujo** (`pytest`, sin GPU, modelo simulado): cada criterio de `spec.md` tiene su prueba.
2. **Batería de conversaciones** con invariantes (`governance/conversaciones.py`): con el modelo simulado en `pytest` y con
   el modelo real en `scripts/robustez.py` (incluye tiempos).
3. **Simulador de clientes** (`scripts/simular_clientes.py`): cientos de conversaciones deformadas; los fallos quedan como
   regresiones permanentes.
4. **Evaluación del modelo por tarea** (`scripts/eval_model.py`, 440 ejemplos).
5. **Verificación de producción** (`scripts/verificar_produccion.py`).
6. **Red team** (`scripts/red_team.py`): tasa de escape y de falso rechazo en el catálogo y en *holdouts*.
