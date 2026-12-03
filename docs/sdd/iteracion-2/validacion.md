# Validación · Iteración 2 · v1 (en curso)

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
| TEN-07 | `test_entidades_solo_con_convenio`; portal del evaluador con columna de concesionaria | ✅ |
| DEM-01 | `test_backoffice.py`; **navegador**: cliente de Motor Andino pide 6 % (umbral 3 %) → aparece en la bandeja del jefe de Motor Andino con su resumen → «Aprobar» → el cliente recibe la propuesta con el descuento sin escribir | ✅ |
| DEM-02 | `test_portal_del_cliente_muestra_tramites_y_avisos`; **navegador**: panel «Mis trámites» con la reserva y 3 avisos | ✅ |
| DEM-03 | `test_comandos_de_prueba_bloqueados_fuera_de_las_pruebas` | ✅ |

## Hallazgos
| Hallazgo | Acción |
|---|---|
| Carrera: el planificador aplicó el recordatorio de 4 h del jefe sobre la espera nueva (la propuesta) porque el jefe decidió justo al vencer | Antes de reanudar se verifica que la espera siga siendo la registrada; prueba `test_planificador_no_aplica_un_plazo_de_una_espera_que_ya_cambio` |
| La verificación en el navegador envió 3 correos reales a una dirección de prueba inventada | El servidor de verificación arranca siempre sin SMTP (`.claude/launch.json`) |
| D2-1: base por concesionaria en vez de columna `tenant_id` | Pendiente de confirmar por el equipo (anotado en `plan.md`) |

Pruebas: **290 en verde**.
