# Validación · Iteración 2 · v1

> Evidencia de que el sistema cumple `spec.md` de la iteración 2. Se completa al cerrar cada tarea.

## Trazabilidad criterio → prueba

| CA | Prueba(s) / evidencia | Resultado |
|---|---|---|
| TEN-01 | Una base por concesionaria (CRM, trazas, buzón, plazos, bandeja, salida de correos); `test_tenants.py`, `test_aislamiento.py` | ✅ |
| TEN-02 | `test_politica_por_concesionaria`, `test_el_umbral_de_descuento_es_el_de_cada_concesionaria`, `test_credito_en_rueda_segura_con_su_monto_critico` | ✅ |
| TEN-03 | `test_catalogo_e_inventario_propios`, `test_conocimiento_por_concesionaria`; índice real: 57 / 16 / 20 fragmentos | ✅ |
| TEN-04 · DA-10 | `test_aislamiento.py` (CRM, estado por código, anulación, trazas, buzón, documentos, reportes, analista, webhook) | ✅ |
| TEN-05 | `test_el_mensaje_no_cambia_la_concesionaria`, `test_la_api_no_acepta_elegir_otra_concesionaria_por_el_identificador` | ✅ |
| TEN-06 | `test_contrasenas_cifradas_y_login`, `test_el_jefe_aprueba_el_descuento_desde_la_bandeja`, `test_un_usuario_no_decide_tramites_de_otra_concesionaria` | ✅ |
| GOB-01 | Constitución v2 aprobada por el equipo (2026-12-03) | ✅ |
| TEN-07 | `test_entidades_solo_con_convenio`; portal del evaluador con columna de concesionaria | ✅ |
| DEM-01 | `test_backoffice.py`; **navegador**: cliente de Motor Andino pide 6 % (umbral 3 %) → aparece en la bandeja del jefe de Motor Andino con su resumen → «Aprobar» → el cliente recibe la propuesta con el descuento sin escribir | ✅ |
| DEM-02 | `test_portal_del_cliente_muestra_tramites_y_avisos`; **navegador**: panel «Mis trámites» con la reserva y 3 avisos | ✅ |
| DEM-03 | `test_comandos_de_prueba_bloqueados_fuera_de_las_pruebas` | ✅ |

| DA-05 · DA-06 | `docs/deep_agents.md`: inventario de agentes, 4 pilares con evidencia (plan en `estado["todos"]`, memoria en `estado["files"]` + checkpointer del hilo `::analista`) | ✅ |
| DA-07 | `test_freno_1…4`, `test_freno_bucle_de_herramientas_repetidas`; con el modelo real: **60/60 ejecuciones cortadas por un freno** (41 bucle, 19 presupuesto) y terminadas con el informe determinista | ✅ |
| DA-08 | `prompts.ANALISTA_V2` (12 bloques) + consulta delimitada `<consulta>…</consulta>` | ✅ |
| DA-09 | `scripts/eval_analista.py`, 30 casos (18/8/4): v1 y v2 **64,2 global** (privado 100, formato 100, juez 43,3, adversos 93,8). Diferencia +0,0 p.p. → **se mantiene v1** (regla ≥ 2 p.p.). El modelo de 3B no completó ninguna investigación propia: la medición no distingue los prompts; sí prueba que los frenos y la terminación funcionan siempre | ✅ (resultado registrado) |
| DEP-01…04 | `docs/despliegue/` (3 diagramas SVG + README con IAM y RLS), `infra/aws/agentcore_main.py`, `infra/aws/Dockerfile.agentcore` | ✅ |
| COS-01 | `scripts/costos.py --medir`: **872 tokens por conversación** (promedio de 6 tipos, modelo real) | ✅ |
| COS-02 · COS-03 | `docs/costos/autoland_costos.xlsx` (verificado recalculando en Excel): nube US$ 1 163/mes, US$ 0,24 por conversación; TCO 3 años US$ 86 229 (nube 50 %); concesionaria base: ROI año 1 −7 %, recuperación 12,9 meses, VAN +S/ 1 580 (conservador −44 %, optimista +21 %); plataforma: VAN US$ 68 439, ROI 3 años 112 % | ✅ |

| GOB-03 | Batería completa con el modelo real tras la iteración 2: **97/97 escenarios**, 170 turnos, mediana 7,4 s, p90 18,4 s; 296 pruebas automáticas | ✅ |

## Hallazgos
| Hallazgo | Acción |
|---|---|
| Carrera: el planificador aplicó el recordatorio de 4 h del jefe sobre la espera nueva (la propuesta) porque el jefe decidió justo al vencer | Antes de reanudar se verifica que la espera siga siendo la registrada; prueba `test_planificador_no_aplica_un_plazo_de_una_espera_que_ya_cambio` |
| La verificación en el navegador envió 3 correos reales a una dirección de prueba inventada | El servidor de verificación arranca siempre sin SMTP (`.claude/launch.json`) |
| D2-1: base por concesionaria en vez de columna `tenant_id` | Confirmado por el equipo el 2026-12-03 |
| El Deep Agent nunca funcionó con el modelo real: la ventana de Ollama (4 096) no alcanzaba | `OLLAMA_NUM_CTX=16384`; ahora planifica y delega, pero el sub-agente de 3B entra en bucle y los frenos lo cortan |
| Con este volumen, la GPU siempre encendida (US$ 1 028/mes) cuesta ~158 veces lo que costarían los mismos tokens en Claude Haiku (US$ 6,49/mes) | Conclusión y recomendación (conclusiones.md) |

Pruebas: **296 en verde**.
