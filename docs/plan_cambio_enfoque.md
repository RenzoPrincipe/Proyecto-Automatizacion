# Plan del cambio de enfoque — Autoland como plataforma para múltiples concesionarias

> Fuentes: `puntos y apuntes.txt` (lo que pide el profesor para esta semana) y las sesiones S11 (Deep Agents y prompts
> avanzados), S12 (despliegue multiagente en AWS + guía) y S13 (ROI y TCO). Estado de partida: `docs/PLAN_TRABAJO.md`.
> Cada tarea marcada con 👤 la revisa y aprueba una persona del equipo antes de seguir (lo exige el marco SDD).

## 1. Qué cambia

| Hoy | Nuevo enfoque |
|---|---|
| Una concesionaria (Autoland) con 4 sedes | **Autoland = plataforma SaaS** para *múltiples concesionarias* (tenants), cada una con sus sedes, inventario, políticas, entidades financieras, personal y datos aislados |
| Documentación por entregable semanal | **Marco SDD** (Spec-Driven Development): constitución → especificación → plan → tareas → validación, por iteración, con revisión humana en cada paso |
| Un Deep Agent (analista) documentado de paso | Deep Agents **identificados y documentados con los 4 pilares** (plan, sub-agentes, memoria, instrucción) y sus frenos; prompt avanzado de **12 bloques** medido con una suite 60/25/15 |
| Plan de AWS en una tabla | **Vista de componentes + vista de arquitectura AWS** (AgentCore Runtime, aislamiento por tenant, IAM) — documentadas, sin desplegar |
| Sin análisis económico | **TCO a 3 años, ROI, recuperación y VAN** con supuestos explícitos y sensibilidad |
| Chat único con `/rol`, `/avanzar` y simuladores | **Demo local completa sin nada simulado**: portal del cliente, CRM/backoffice del personal, temporizadores reales, documentos reales, mensajería y entidades como servicios |

Lo que ya existe y se reutiliza: AG-01/AG-02 fieles al BPMN, supervisor híbrido, Deep Agent analista (deepagents:
`write_todos`, sistema de archivos, 3 sub-agentes), LLM propio en Ollama/Vega, cabezas calibradas, RAG, MCP, red de
seguridad, batería de robustez y simulador (sirven como la *validación* del SDD).

## 2. Estructura SDD en el repositorio

```
docs/sdd/
  constitution.md                 # principios no negociables (v1 en iteración 1, v2 actualizada en iteración 2) 👤
  organizacion.md                 # sector automotriz y Autoland como plataforma multi-concesionaria
  iteracion-1/  spec.md · plan.md · tasks.md · validacion.md
  iteracion-2/  spec.md · plan.md · tasks.md · validacion.md
AGENTS.md                         # cómo trabajan los agentes de código con el SDD (ya existe: se amplía)
```

## 3. Iteración 1 — SDD y organización escalada

| # | Tarea | Entregable | 👤 |
|---|---|---|---|
| 1.1 | Describir el sector y la organización **escalada**: mercado de concesionarias en Perú, por qué una plataforma para varias y no una sola, actores y roles por tenant | `organizacion.md` | |
| 1.2 | **Constitución v1**: principios (humano en el tramo crítico, el LLM propone y las reglas validan, privacidad Ley 29733, aislamiento por tenant, trazabilidad, nada se ejecuta sin evidencia, métrica antes que opinión) | `constitution.md` | 👤 |
| 1.3 | **Mapeo de procesos → especificación**: de los BPMN TO-BE a `spec.md` (actores, eventos, tareas, esperas HITL, reglas, criterios de aceptación verificables por proceso) | `iteracion-1/spec.md` | 👤 |
| 1.4 | **Plan técnico** (capas, agentes, datos, decisiones) y **tareas** (cada una con su prueba) | `plan.md`, `tasks.md` | 👤 |
| 1.5 | **Validación**: trazabilidad criterio → prueba (`pytest`, batería de robustez, simulador, `eval_model.py`) con resultados | `validacion.md` | |
| 1.6 | `AGENTS.md` con el flujo SDD | `AGENTS.md` | |

## 4. Iteración 2 — Deep Agents, multi-tenant, despliegue y costos

### 4.1 Deep Agents (S11)
- **Inventario**: hoy hay un Deep Agent (Analista virtual) con 3 sub-agentes (`datos-crm`, `auditor-decisiones`,
  `politicas`). AG-01/AG-02 y el supervisor son grafos deterministas del BPMN (se documenta por qué *no* son Deep Agents).
- **4 pilares documentados con evidencia del código**: dónde planifica (`write_todos` → `todos` en el estado), sub-agentes
  y su contexto aislado (`task`), memoria (`files` del StateBackend en el estado + checkpointer por hilo), instrucción; y
  los **4 frenos** (recursion_limit, presupuesto, profundidad de delegación, política de terminación). Diagrama del agente.
- **Prompt avanzado de 12 bloques** (rol y misión · contexto operativo · jerarquía de confianza · herramientas y permisos ·
  proceso de trabajo · delegación a sub-agentes · contenido no confiable · límites duros · datos sensibles · presupuesto y
  parada · escalamiento · formato de salida), con delimitación `<consulta>…</consulta>` declarada como dato.
- **Medirlo** (S11: “ninguna mejora sin medirla”): suite 60 % representativos / 25 % límite / 15 % adversos (30–100
  casos), 3 métricas deterministas + juez; comparar prompt v1 (actual) vs v2 (12 bloques) y conservar solo si mejora.
- **Deep Agent por tenant**: el analista solo ve los datos de su concesionaria.

### 4.2 Multi-tenant (escalado)
- `tenant_id` en todo: CRM (todas las tablas), checkpoints/hilos, trazas, decisiones, alertas, índice RAG (una colección
  por concesionaria), políticas (`configs/tenants/<id>.yaml` sobre la base) y entidades financieras por concesionaria.
- **Identidad**: inicio de sesión del personal por concesionaria y rol (local: usuarios con contraseña cifrada; AWS: Cognito
  con claim `tenant_id`). El tenant sale del token, **nunca del prompt**.
- Pruebas de aislamiento: ningún agente, herramienta ni consulta cruza tenants (regla del curso).
- Semilla con 2–3 concesionarias de ejemplo, cada una con su catálogo y reglas.

### 4.3 Constitución v2 (👤) — se actualiza con multi-tenant, Deep Agents y operación.

### 4.4 Despliegue (S12) — solo documentado
- **Vista de componentes** (6 componentes con interfaces nombradas) y **vista de arquitectura AWS** (CloudFront+S3,
  WAF, Cognito, API Gateway, AgentCore Runtime ARM64:8080, ECR, modelo propio en endpoint + Bedrock opcional, Aurora
  Serverless v2 con pgvector, S3, DynamoDB/AgentCore Memory, Secrets Manager, CloudWatch), fronteras, iconos oficiales.
- Diagrama de aislamiento por tenant (Cognito → IAM → esquema/RLS → log group) y permisos IAM derivados.
- Plantilla del entrypoint `BedrockAgentCoreApp` y Dockerfile ARM64 en `infra/aws/` (listos, no desplegados).

### 4.5 Costos (S13) — con supuestos
- Costo por invocación **medido** (tokens reales por turno desde las trazas) × tarifas; factura mensual por servicio.
- Hoja **TCO a 3 años** (implementación + nube + operación, con los costos ocultos), **ROI** del cliente (concesionaria)
  y del proveedor (plataforma), **recuperación**, **VAN al 12 %** y **sensibilidad** 30/50/65 % de recuperación efectiva.
- Entregable en Excel con los supuestos al lado de cada número.

### 4.6 Conclusiones.

## 5. Demo local completa “sin nada simulado”

| Pieza | Hoy | Para la demo |
|---|---|---|
| Portal del cliente | Chat único | Chat + **subida de documentos reales** (PDF/imagen) + estado de su trámite + sus notificaciones |
| CRM / backoffice | Comandos `/rol`, `/reporte`, `/corregir` | **App web del personal** por concesionaria y rol: inventario, reservas, expedientes, **bandeja de aprobaciones HITL** (descuentos, disponibilidad, entidad, datos), alertas, tablero A9 + salud, trazas y el Analista virtual |
| Temporizadores | Reloj simulado `/avanzar` | **Planificador real** en segundo plano que reanuda los hilos al vencer los plazos (duraciones configurables por concesionaria para la demo; `/avanzar` queda solo para pruebas) |
| Documentos | Archivos `.txt` de ejemplo | Extracción de texto de PDF (y OCR de imágenes con Tesseract, instalación manual) |
| Mensajería al cliente | Registro en `outbox.jsonl` | Canal real (ver decisión D1) |
| Entidades financieras | Respuesta simulada | Servicio aparte con su propia API y portal (ver decisión D2) |
| Datos | Una concesionaria | 2–3 concesionarias con datos de ejemplo realistas |
| Validación de la demo | — | Guion de demo paso a paso + batería de robustez y simulador corriendo contra el sistema real |

Cosas que tendrás que hacer a mano (te aviso en su momento): instalar Tesseract si quieres OCR de imágenes; crear el
canal de mensajería elegido y pegar su token en `.env`; tomar o revisar las capturas del documento final.

## 6. Documento final por iteración
Documento Word (mismo formato del curso que `TRABAJO LAB SEM 10.docx`) con los puntos de cada iteración: texto,
diagramas y **capturas** de la demo, el CRM, LangSmith/trazas, la suite de prompts y la hoja de costos. Queda fuera del
repositorio (como el resto del material del curso).

## 7. Orden de trabajo propuesto

1. **Preparación**: sacar `puntos y apuntes.txt` del repositorio (decisión D4) y crear `docs/sdd/`.
2. **Iteración 1** (documentos SDD, 1.1–1.6) → revisión del equipo.
3. **Multi-tenant** en el código (4.2), porque todo lo demás se apoya en él.
4. **Demo sin simulaciones** (sección 5): CRM/backoffice, portal del cliente, planificador, documentos, mensajería, entidades.
5. **Deep Agents** (4.1): documentación, prompt de 12 bloques y suite de medición.
6. **Despliegue y costos** (4.4–4.5), **constitución v2** y **conclusiones**.
7. **Validación final** (pruebas, robustez, simulador, guion de demo) y **documento con capturas**.

Cada paso termina con pruebas en verde, commit y actualización de `docs/PLAN_TRABAJO.md`.

## 8. Decisiones del equipo (2026-12-02)
- **D1 Mensajería real: correo (SMTP).** Acuse, propuesta, recordatorios y avisos llegan al correo del cliente. Manual:
  crear una contraseña de aplicación (p. ej. Gmail) y ponerla en `.env` (`SMTP_*`); el portal muestra además el historial.
- **D2 Entidades financieras: servicio local con portal de evaluador.** Un servicio aparte (otro puerto) actúa como la
  API de cada banco; una persona entra a su portal y aprueba, observa o rechaza el expediente; AG-02 recibe la respuesta
  por la API, como con un banco real.
- **D3 Tres concesionarias** en la demo, cada una con sus sedes, catálogo, políticas, entidades y personal.
- **D4 `puntos y apuntes.txt` se borra también del historial** de GitHub (reescritura + push forzado, con respaldo local
  previo, como se hizo con los .docx/.pdf) y queda en `.gitignore`.
