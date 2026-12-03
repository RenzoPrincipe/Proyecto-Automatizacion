# Plan técnico · Iteración 2 · v1

> Cómo se cumple `spec.md` de la iteración 2 respetando la constitución. Estado: **aprobado por el equipo el 2026-12-02.**

## 1. Orden de trabajo (cada bloque termina con pruebas en verde y commit)

1. **Multi-tenant** (TEN-01…07): todo lo demás se apoya en él.
2. **Identidad y backoffice** (TEN-06, DEM-01…03): sesiones del personal y bandeja HITL.
3. **Deep Agents** (DA-05…10): frenos, prompt de 12 bloques, suite y medición.
4. **Despliegue y costos** (DEP-01…04, COS-01…03).
5. **Constitución v2, conclusiones, guion de demo y validación** (GOB-01…03, DEM-04).

## 2. Decisiones de diseño

| # | Decisión | Por qué |
|---|---|---|
| D2-1 | **Ajuste en la implementación (pendiente de confirmar por el equipo): una base por concesionaria** (CRM, trazas, buzón, plazos; aislamiento por construcción, equivale a un esquema por tenant en AWS) en lugar de **tenant como columna** (`tenant_id`) en las bases locales (SQLite), filtrada en una sola capa de acceso (`crm`, `governance`, `buzon`, `planificador`) que recibe el tenant del contexto de la petición; en AWS se traduce a esquema/RLS en Aurora | Aislamiento verificable en un solo lugar; misma regla local y en la nube |
| D2-2 | **Contexto de tenant** con `contextvars`: la API lo fija a partir de la URL del cliente (`/c/{tenant}`) o de la sesión del personal; agentes y herramientas lo leen, **nunca lo reciben del LLM** | El tenant no puede inyectarse por un mensaje (TEN-05) |
| D2-3 | **Hilos con prefijo de tenant** (`{tenant}:{conversación}`) en el checkpointer | Las conversaciones de dos concesionarias no se mezclan aunque compartan base |
| D2-4 | **Política en capas**: `policy.yaml` (base) ⊕ `configs/tenants/<id>.yaml` (sobrescritura) | Un motor, reglas distintas por negocio (organizacion.md) |
| D2-5 | **Una colección Chroma por tenant** (`conocimiento_<tenant>`), con la base común de políticas + el catálogo de cada concesionaria | El RAG no devuelve el catálogo de otra concesionaria |
| D2-6 | **Sesiones del personal** con usuario y contraseña cifrada (PBKDF2 de la biblioteca estándar) y cookie firmada; roles por tenant. En AWS: Cognito con claim `tenant_id` | Sin dependencias nuevas; el rol sale de la sesión, no de `/rol` |
| D2-7 | **Backoffice** = páginas HTML servidas por la misma API (sin framework de frontend), que llaman a endpoints que reanudan las esperas HITL con `Command(resume=…)` y el rol de la sesión | Reusa los nodos de retorno del BPMN (validan el rol con `politica.puede`) |
| D2-8 | **Frenos del Deep Agent**: `recursion_limit` (ya existe), presupuesto de tokens con un callback que corta al superarlo, sub-agentes sin la herramienta `task` (no delegan) y terminación con el informe determinista | Los 4 límites de S11 en el estado/configuración, no en la esperanza |
| D2-9 | **Suite de medición** en `governance/suite_analista.py` + `scripts/eval_analista.py`: casos 60/25/15 con resultados esperados verificables, 3 métricas deterministas (cifras respaldadas, sin datos personales, formato) + juez LLM; informe v1 vs v2 | «Ninguna mejora sin medirla» (S11) |
| D2-10 | **Costos** con un script que lee las trazas (tokens por turno) y genera el Excel con `openpyxl` (supuestos en celdas visibles, fórmulas vivas) | El costo por conversación es medido, no inventado |
| D2-11 | **Diagramas** de componentes y arquitectura en SVG/HTML generados desde el repositorio (como `diagrama_capas.py`), con iconos oficiales de AWS | Versionables y reproducibles |

## 3. Riesgos
- El modelo local de 3B planifica con dificultad: el guardián de hechos y la terminación determinista garantizan una
  respuesta correcta aunque el plan falle; la suite mide cuánto aporta cada prompt.
- La migración a `tenant_id` toca todas las tablas: se agrega con valor por defecto `autoland-norte` para no romper la
  iteración 1, y una prueba recorre cada vía de acceso con dos tenants.
