# Autoland · Automatización agéntica con LangChain + Llama 3.2 3B

Concesionaria Autoland: dos procesos críticos automatizados con agentes y supervisión humana (HITL),
según los BPMN TO-BE de `docs/`:

- **AG-01 · Atender la consulta de reserva** — del primer contacto a la reserva confirmada.
- **AG-02 · Gestionar el expediente de crédito vehicular** — del pedido del cliente a la respuesta de la entidad.

Todo se opera desde **una sola caja de texto** (estilo ChatGPT): el cliente conversa, y el asesor, el jefe de
ventas y el analista intervienen en el mismo chat cambiando de rol (`/rol jefe`). No hay formularios.

Se ejecuta **en local** (VS Code + Claude Code) y está preparado para **AWS** (`infra/aws/README.md`).

---

## 1. Arquitectura → código

| Capa del diagrama | Implementación |
|---|---|
| Portal + API REST + chat | FastAPI + `src/autoland/api/static/index.html` (una caja de texto, respuestas en streaming SSE) |
| **Orquestador** — supervisor LangGraph híbrido | `graphs/supervisor.py` · StateGraph · plan multi-intención (el LLM propone, las reglas validan) + coordinador secuencial + síntesis · AG-01 y AG-02 como **subgrafos con estado privado** · checkpointer SQLite/memoria/Postgres · `Send` para paralelo · memoria por `thread_id` |
| **LCEL** (LangChain Core) | `llm/cadenas.py` · `prompt \| llm \| parser` con `with_fallbacks`, `batch`, `stream` · salida estructurada Pydantic (`llm/esquemas.py`) |
| **Analista virtual (Deep Agent)** | `agents/analista.py` · `deepagents`: plan con `write_todos`, archivos virtuales, subagentes datos-crm / auditor-decisiones / políticas · `/investigar` (solo personal, solo lectura) |
| **Consultas generales** | `agents/consultor.py` · el LLM conversa libre con datos de herramientas `@tool` de solo lectura (elegidas por reglas; ciclo `bind_tools` opcional) y un guardián de hechos · cadena RAG LCEL de respaldo (`knowledge/rag.py`) |
| **Capa de decisión** (Sistema 1) | `decision/` · `decide_texto / decide_puntajes / decide_booleano` → opción, **p** calibrada, ruta |
| **Política** determinista | `configs/policy.yaml` · umbral de descuento 5 %, plazos 12 h · 24 h · 3 d · 10 d, criterios, permisos por rol |
| **Compuerta HITL por riesgo** | `p ≥ τ_auto` ejecuta · `τ_rev ≤ p < τ_auto` revisión humana · `p < τ_rev` escala (LangGraph `interrupt`) |
| **A0** Ingesta + conocimiento | `knowledge/` · RAG multiformato con compuerta de datos personales (Ley 29733) |
| **D1 Ventas A1–A4** | `graphs/reserva.py` · A1 disponibilidad multi-instancia por sede (30 s) · A2 precio (RAG) · A3 alternativa · A4 conversacional |
| **D2 Créditos A5–A8** | `graphs/credito.py` · A5 extracción por documento (3 min) · A6 entidad · A7 envío con 3 reintentos · A8 conversacional |
| **A9** Reportería | `reporting/` · comando `/reporte` (lee trazas, no modifica nada) |
| **Capa cognitiva** (Sistema 2) | `llm/` · **AutolandLLM = Llama 3.2 3B Instruct (Hugging Face) + QLoRA** · `get_llm()`: hf · ollama · endpoint · mock |
| **Conocimiento** | Chroma + embeddings multilingües HF (pgvector en AWS) · CRM simulado (SQLite ⇄ Google Sheets) |
| **Herramientas MCP** | `tools/` (mcp-crm, mcp-mensajería, mcp-documentos, mcp-entidades) · `mcp_servers/serve.py` (FastMCP) |
| **Gobierno** | `governance/` · trazas, decisiones, feedback, idempotencia · LangSmith opcional |
| **Bucle de calibración** | `scripts/calibrate.py` · Brier y ECE por tipo de decisión → τ reajustados → alarma de deriva |

Reglas que cumple cada agente: **políticas del negocio, no exponer datos personales y trazar todo.**

```
autoland/
├── CLAUDE.md                  ← guía para Claude Code (convenciones y comandos)
├── .claude/commands/          ← /probar-flujo, /entrenar, /nuevo-nodo
├── .vscode/                   ← intérprete, depuración (chat, entrenamiento) y tareas 1→7
├── configs/                   ← policy.yaml (política) · training.yaml (QLoRA)
├── data/
│   ├── seed/                  ← "Google Sheets" simulado: inventario, precios, entidades
│   ├── knowledge/             ← políticas, FAQ, catálogo (RAG)
│   ├── sample_docs/           ← DNI y boletas de ejemplo (OCR simulado)
│   └── sim/                   ← datos simulados de entrenamiento (generados)
├── docs/                      ← BPMN, contexto y diagrama de arquitectura
├── infra/                     ← Dockerfile, docker-compose, guía AWS
├── mcp_servers/               ← servidores MCP reales (FastMCP)
├── models/                    ← base/ (Llama), adapters/ (QLoRA), heads/ (cabezas) — no se versiona
├── scripts/                   ← semilla, descarga HF, datos, entrenamiento, evaluación, calibración
├── src/autoland/
│   ├── api/                   ← FastAPI + interfaz de chat
│   ├── chat.py                ← motor del chat (mensajes, comandos, reanudación de esperas)
│   ├── graphs/                ← supervisor, AG-01 (reserva), AG-02 (crédito)
│   ├── agents/                ← extracción, decisión (A3, A6), conversacional (A4, A8)
│   ├── decision/              ← decide(), política, cabezas calibradas, reglas
│   ├── llm/                   ← get_llm(), Llama local con QLoRA, prompts
│   ├── knowledge/  tools/  governance/  reporting/
└── tests/                     ← 52 pruebas sin GPU (procesos + conceptos S09 + analista virtual + supervisor híbrido)
```

**Sesión 09 (LangChain + LangGraph):** el mapa diapositiva → archivo → prueba está en
[`docs/cumplimiento_S09.md`](docs/cumplimiento_S09.md).

---

## 2. Requisitos

- Windows 10/11 (o Linux/macOS), **Python 3.11 o 3.12**, VS Code con las extensiones Python y Claude Code.
- **GPU NVIDIA con 8 GB+ de VRAM** para entrenar QLoRA y para inferencia rápida (sin GPU el chat corre en CPU, lento).
- ~20 GB libres (modelo base 6.5 GB + adaptador + entorno).
- Cuenta de Hugging Face con la licencia de **meta-llama/Llama-3.2-3B-Instruct** aceptada y un token de lectura.

## 3. Instalación (PowerShell en la terminal de VS Code)

```powershell
cd C:\Users\RICARTER\Documents\autoland        # donde descomprimiste el proyecto
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -U pip

# PyTorch con CUDA (elige la versión de tu driver: cu121 / cu124 / cu126)
pip install torch --index-url https://download.pytorch.org/whl/cu124
pip install -r requirements.txt
pip install -r requirements-train.txt          # entrenamiento QLoRA
pip install -e .                               # paquete autoland en modo editable

copy .env.example .env                         # y pega tu HF_TOKEN
python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
```

## 4. Modelo: descarga, datos simulados y entrenamiento

En VS Code: **Terminal → Ejecutar tarea** y sigue las tareas numeradas, o:

```powershell
python scripts/seed_data.py          # 1. CRM simulado (35 vehículos, 4 sedes, 4 entidades)
python scripts/download_model.py     # 2. Llama 3.2 3B Instruct directo desde Hugging Face → models/base/
python scripts/generate_data.py      # 3. 3,670 ejemplos simulados (88 % train / 12 % eval)
python scripts/train_heads.py        # 4. cabezas calibradas de la capa de decisión (segundos, CPU)
python scripts/train_qlora.py        # 5. QLoRA 4-bit (≈30–60 min en una GPU de 8–12 GB)
python scripts/eval_model.py         # 6. métricas por tarea (compara con --reglas)
python scripts/ingest_knowledge.py   # 7. índice RAG (Chroma)
```

Prueba rápida del entrenamiento antes de la corrida completa: `python scripts/train_qlora.py --max-steps 30`.

**Qué aprende el modelo** (`Contexto_Autoland.md` §6): clasificar la intención · extraer la consulta de reserva ·
extraer la solicitud de crédito · extraer campos de DNI y boletas · sugerir una alternativa · elegir la entidad
financiera con motivo y confianza · redactar los 13 tipos de mensaje al cliente. Los datos mezclan WhatsApp,
llamada y visita; tonos formal, coloquial y con faltas; y los casos límite de los diagramas.
Los prompts de `llm/prompts.py` son los mismos en entrenamiento e inferencia.

## 5. Ejecutar el chat

Son dos programas (art. 7.2: nada simulado). En dos terminales:

```powershell
uvicorn servicio_entidades.app:app --app-dir src --port 8100   # entidades financieras + portal del evaluador
```
```powershell
uvicorn autoland.api.main:app --app-dir src --port 8000         # o F5 → "Autoland · Chat (API + interfaz)"
```
Abre http://localhost:8000 (elige la concesionaria; chat del cliente con el clip 📎 y «Mis trámites»),
http://localhost:8000/backoffice (personal: crea los usuarios con `python scripts/usuarios_demo.py`; las contraseñas
quedan en `data/runtime/usuarios_demo.txt`) y
http://localhost:8100/portal (evaluador de la entidad: aprueba, rechaza o pide un documento; el aviso llega solo al
chat). Configura en `.env` el correo SMTP (contraseña de aplicación) y, para la demo, `PLAZOS_ESCALA=60` (una hora del
negocio pasa en un minuto). Documentos de prueba de personas ficticias: `python scripts/documentos_demo.py`.
Sin GPU o sin modelo aún: F5 → **"Autoland · Chat sin GPU (mock)"** (agentes con reglas y plantillas).

## 6. Guion de demostración (todo en la caja de texto)

**Reserva con descuento fuera del umbral (HITL jefe de ventas) y recordatorio de 12 h**
```
Hola, quiero reservar un Tucson en Trujillo con 8% de descuento por whatsapp
/rol jefe
apruebo
/rol cliente
/avanzar 12h            ← recordatorio automático
sí, confirmo            ← reserva confirmada + constancia + trazas
```
Variantes: `rechazo` (se aplica el 5 % del sistema) · `/avanzar 24h` (se libera el bloqueo) · `quiero reservar el Mazda 3 en Lima` (sin stock → A3 propone alternativa).

**Crédito con documento adicional y aprobación**
```
Soy Ana Torres, DNI 45781236, gano 5680 soles, quiero crédito para un Corolla con inicial de 20000 a 48 meses, adjunto dni_ana.txt
aquí va boleta_ana.txt  ← la entidad pidió la boleta; se adjunta, valida y reenvía → crédito aprobado
```
Variantes: repetir el mismo mensaje en `/nuevo` (duplicado por idempotencia) · `/avanzar 3d` sin enviar la boleta
(escala al asesor) · Luis Quispe con `dni_luis.txt y boleta_luis.txt` y un Frontier (sin entidad elegible → `/rol analista`).

**Supervisor híbrido: reserva y crédito en un solo mensaje**
```
Quiero reservar un Corolla en Piura y financiarlo: soy Ana Torres, DNI 45781236, gano 5680 soles, inicial de 20000 a 48 meses, adjunto dni_ana.txt y boleta_ana.txt
sí, confirmo            ← AG-01 confirma la reserva → AG-02 financia ESE vehículo → el supervisor resume ambos trámites
```
Si respondes «no» a la propuesta, la reserva se libera y el crédito no se inicia. Se desactiva con
`supervisor.multi_intencion: false` en `configs/policy.yaml`.

**Supervisión humana del estado (LangGraph `update_state` y `get_state_history`)**
```
quiero reservar un Corolla      ← AG-01 espera la sede
/rol asesor
/corregir sede Piura            ← el asesor sobrescribe el dato; la espera se conserva
/historial                      ← checkpoints del hilo y del subgrafo en espera
/rol cliente
listo                           ← el flujo continúa con la sede corregida
```

**Consulta general (conversación libre con datos reales)**: «hola», «¿Cuál es el horario de atención?» o «¿Qué me
recomiendas para una familia?» (el supervisor clasifica «otro» → se consultan políticas, precios o inventario según
lo que mencione el cliente y el LLM redacta con sus palabras; un guardián descarta cifras o modelos inventados).

**Analista virtual (Deep Agent) para el personal**
```
/rol jefe
/investigar ¿cómo van las reservas confirmadas por sede y cuántas decisiones pasaron a revisión humana?
```
Planifica, delega en sus subagentes y entrega un informe. Para planes reales configura `ANALISTA_MODEL` o
`ANALISTA_ENDPOINT_URL` (ver `.env.example`); con el modelo 3B o el mock entrega el informe determinista.

**Otros comandos:** `/estado`, `/trazas`, `/reporte` (A9), `/docs`, `/canal llamada`, `/reiniciar`, `/ayuda`.

**Excepciones del BPMN** — arranca el servidor con alguna variable en `1`: `ORQUESTADOR_FALLA`, `DISPONIBILIDAD_FALLA`,
`ALTERNATIVA_FALLA`, `EXTRACCION_FALLA`, `DECISION_FALLA`, `ENTIDAD_API_FALLA`, `MENSAJERIA_FALLA`.

## 7. Cómo encaja el modelo con las decisiones

- El LLM **propone** (extracción, motivo, redacción); las **reglas validan** (catálogo, rangos, guardián de hechos
  que exige conservar precios, códigos y entidad). Si la salida no pasa, se usa el respaldo determinista.
- Las decisiones de texto (intención, confirmación, aprobación) usan la **cabeza calibrada**; con `DECISION_BACKEND=llm`
  usan la probabilidad de cada opción calculada por Llama (log-verosimilitud).
- Cada respuesta humana en una compuerta se guarda como etiqueta → `python scripts/calibrate.py` muestra Brier/ECE y sugiere τ.
- Evaluación continua: `python scripts/eval_langsmith.py` (dataset + experimento en LangSmith con evaluador de
  exactitud y juez LLM; `--local` sin cuenta). `scripts/eval_model.py` evalúa en lote con `Runnable.batch`.

> Los datos son simulados y salen de plantillas: las métricas de evaluación serán optimistas. Para una
> medición honesta, escribe a mano 50–100 mensajes reales de clientes y evalúa sobre ellos.

## 8. Trabajar con Claude Code

`CLAUDE.md` le da a Claude Code el mapa del proyecto y las convenciones. Comandos incluidos:
`/probar-flujo reserva`, `/entrenar`, `/nuevo-nodo <tarea BPMN>`. Pruebas: `python -m pytest -q`.

## 9. Hacia AWS

Cada capa cambia por variable de entorno (`LLM_BACKEND=endpoint`, pgvector, Postgres para checkpoints y CRM,
EventBridge para los temporizadores). Detalle en `infra/aws/README.md`; ensayo local con `infra/docker-compose.yml`.
