# Tareas · Iteración 1 · v1

> Cada tarea cubre criterios de `spec.md`, tiene su prueba y su commit. Estado: ✅ hecha · 🔄 en curso · ⬜ pendiente.

| ID | Tarea | Cubre | Prueba / evidencia | Estado |
|---|---|---|---|---|
| T1-01 | Subgrafo AG-01 con un nodo por tarea del BPMN de reserva, esperas HITL y temporizadores | RES-01…10 | `tests/test_reserva.py` | ✅ |
| T1-02 | Subagentes en paralelo (A1 por sede con timeout, A2 precio, acuse) y fan-in | RES-04, RES-05 | `test_fallo_disponibilidad_va_al_asesor` | ✅ |
| T1-03 | Bloqueo atómico del vehículo | RES-07 | `test_bloqueo_atomico_concurrente`, `test_vehiculo_reservado_por_otro` | ✅ |
| T1-04 | Subgrafo AG-02: contrato, idempotencia, inventario, extracción por documento, entidad, envío con reintentos, documento adicional, plazos | CRE-01…10 | `tests/test_credito.py` | ✅ |
| T1-05 | Supervisor híbrido: intención calibrada, plan multi-intención, coordinador y síntesis | CHAT-01, CHAT-04 | `tests/test_supervisor_hibrido.py` | ✅ |
| T1-06 | Asistente de consultas con datos reales y guardián de hechos | CHAT-05 | `tests/test_s09.py` | ✅ |
| T1-07 | Deep Agent «Analista virtual» (plan, sub-agentes, archivos, solo lectura) | DA-01…04 | `tests/test_analista.py` | ✅ |
| T1-08 | Modelo AutolandLLM: datos simulados, QLoRA en Colab, GGUF en Ollama (GPU integrada), evaluación por tarea | NF-04 | `scripts/eval_model.py` (ver validación) | ✅ |
| T1-09 | Modo producción y verificación de componentes | NF-01 | `tests/test_produccion.py`, `scripts/verificar_produccion.py` | ✅ |
| T1-10 | Desvíos en las esperas de datos y oferta de modelos por sede | RES-02, RES-03, CRE-02 | `tests/test_desvio.py` | ✅ |
| T1-11 | Red de seguridad del chat | ROB-01…05 | `tests/test_robustez.py` (batería) | ✅ |
| T1-12 | Intención «consulta» y regla «sin señales de trámite no se abre AG-01/AG-02» | CHAT-01, CHAT-02, CHAT-03 | escenarios `fuera_de_dominio_con_sede`, `requisitos_credito`, `sedes` | ✅ |
| T1-13 | Simulador de clientes y regresiones permanentes | ROB-03, ROB-04 | `tests/test_simulador.py`, `tests/casos_regresion.json` | ✅ |
| T1-14 | Salud conversacional y alertas | ROB-06 | `tests/test_salud.py` | ✅ |
| T1-15 | Pruebas de la falla del orquestador (AG-01 y AG-02) y de la extracción (huecos hallados en la validación) | RES-12, CRE-05 | `test_fallo_del_orquestador_*`, `test_fallo_de_extraccion_pasa_al_analista` | ✅ |
| T1-17 | Límites del chat: rechazo de pedidos ilícitos y consejos/hipótesis al asistente (hallazgo de una prueba del equipo) | CHAT-07, CHAT-08 | `tests/test_limites.py`, escenarios de «seguridad» y «consulta» | ✅ (spec pendiente de revisión) |
| T1-18 | Defensa en profundidad: reglas + juez de propósitos (lista blanca) + capa suave, asistente acotado, moderación de salida, red team con holdouts, `/rechazos` y métricas (Llama Guard 1B/8B evaluados y descartados) | ROB-07…10 | `tests/test_moderacion.py`, `scripts/red_team.py`, validación §5 | ✅ escape residual documentado (spec pendiente de revisión) |
| T1-19 | Correo real: correo del cliente en los contratos, envío SMTP con reintentos y alerta | INT-01 | `test_servicios_reales.py` (4 pruebas de correo) | ✅ |
| T1-20 | Servicio de entidades (API + base propia) y cliente HTTP en A7 | INT-02 | `test_servicios_reales.py` (token, servicio caído → reintentos) | ✅ |
| T1-21 | Portal del evaluador y *webhook* que reanuda AG-02 | INT-03 | `test_servicios_reales.py` (portal → webhook → buzón) + prueba en el navegador | ✅ |
| T1-22 | Subida de documentos, extracción PDF/OCR y validación del DNI | INT-04 | `test_servicios_reales.py` (PDF real subido, imagen sin OCR, formatos) + prueba en el navegador | ✅ |
| T1-23 | Planificador de plazos con escala de demo | INT-05 | `test_servicios_reales.py` (12 h, 24 h, escala de demo) + prueba en el navegador | ✅ |
| T1-24 | Verificación de producción de los servicios nuevos | INT-06 | `test_servicios_reales.py::test_produccion_verifica_los_servicios_reales` | ✅ |
| T1-25 | Catálogo de casos de negocio: 24 recorridos con el modelo real, 16 errores corregidos, anulación de reservas, extranjeros, independientes; BPMN de reserva (respuesta clasificada + anulación) y de crédito actualizados | CHAT-09…12, RES-13…20, CRE-13…17, ROB-11 | `tests/test_casos_negocio.py`, 23 escenarios «negocio», `casos_de_negocio.md` | ✅ |
| T1-16 | Documentación SDD de la iteración (constitución, organización, spec, plan, tareas, validación) y `AGENTS.md` | Const. art. 8 | `docs/sdd/` | ✅ aprobada por el equipo (2026-12-02) |
