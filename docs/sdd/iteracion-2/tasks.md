# Tareas · Iteración 2 · v1

> Cada tarea cubre criterios de `spec.md`, tiene su prueba y su commit. Estado: ✅ hecha · 🔄 en curso · ⬜ pendiente.

| ID | Tarea | Cubre | Prueba / evidencia | Estado |
|---|---|---|---|---|
| T2-01 | Contexto de tenant (`contextvars`) y `tenant_id` en CRM, gobierno, buzón, planificador, contactos y documentos | TEN-01, TEN-05 | `tests/test_tenants.py` | ✅ |
| T2-02 | Semilla de 3 concesionarias (sedes, catálogo, precios, entidades) y política por tenant | TEN-02, TEN-03 | pruebas de política y semilla | ✅ |
| T2-03 | Hilos con prefijo de tenant, RAG por tenant y servicio de entidades con tenant | TEN-01, TEN-03, TEN-07 | `test_tenants.py` | ✅ |
| T2-04 | Pruebas de aislamiento por cada vía de acceso (herramientas, SQL, RAG, reportes, reanudaciones, analista) | TEN-04, DA-10 | `test_aislamiento.py` | ✅ |
| T2-05 | Sesiones del personal (usuarios por tenant y rol, contraseña cifrada) | TEN-06 | `test_sesiones.py` | ✅ |
| T2-06 | Backoffice: bandeja HITL, reservas, expedientes, inventario, alertas, tablero, moderación, analista | DEM-01 | pruebas de endpoints + navegador | ✅ |
| T2-07 | Portal del cliente por concesionaria (chat, estado, notificaciones) y retiro de comandos de prueba | DEM-02, DEM-03 | pruebas + navegador | ✅ |
| T2-08 | Inventario de agentes y documentación de los 4 pilares (con diagrama) | DA-05, DA-06 | `docs/deep_agents.md` | ✅ |
| T2-09 | Frenos del Deep Agent (presupuesto de tokens, profundidad, terminación) | DA-07 | `test_analista.py` | ✅ |
| T2-10 | Prompt de 12 bloques + suite 60/25/15 + medición v1 vs v2 | DA-08, DA-09 | `scripts/eval_analista.py` | ✅ (se mantiene v1) |
| T2-11 | Vista de componentes, arquitectura AWS y aislamiento por tenant; plantillas AgentCore | DEP-01…04 | `docs/despliegue/`, `infra/aws/` | ✅ |
| T2-12 | Costo por conversación medido + Excel de TCO, ROI, recuperación, VAN y sensibilidad | COS-01…03 | `scripts/costos.py`, `docs/costos/` | ✅ |
| T2-13 | Constitución v2 (revisión humana) y conclusiones | GOB-01, GOB-02 | `constitution.md`, `conclusiones.md` | 🔄 constitución v2 aprobada; conclusiones en ajuste |
| T2-14 | Guion de demo y validación de la iteración | DEM-04, GOB-03 | `guion_demo.md`, `validacion.md` | ✅ |
