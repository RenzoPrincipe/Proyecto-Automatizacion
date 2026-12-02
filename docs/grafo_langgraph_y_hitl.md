# Grafo LangGraph de Autoland y puntos HITL frente a los BPMN TO-BE

No requiere el modelo entrenado: los nodos salen de los grafos compilados (`get_graph()`) y las rutas, de los
`Command(goto=...)` del código. Fuentes: `src/autoland/graphs/supervisor.py`, `reserva.py`, `credito.py`, `state.py`,
`configs/policy.yaml`, `docs/Atender_Consulta_Reserva_TO-BE_Agentico.bpmn` y
`docs/Gestionar_Expediente_Credito_TO-BE_Agentico.bpmn`.

> **Dibujo automático de LangGraph.** El ruteo de negocio se hace con `Command(goto=...)` dentro de cada nodo. Para
> que LangGraph dibuje esas aristas, cada nodo declara sus destinos en la firma (`-> Command[Literal[...]]`) y el
> nodo `esperar` declara a qué nodos puede volver (`RETORNOS`, el `path_map` de `add_conditional_edges`).
> `python scripts/exportar_grafo.py` genera `docs/grafo_langgraph_auto.html` con el grafo dibujado por la propia
> librería (`get_graph().draw_mermaid()`), incluida la vista `xray` con los subgrafos expandidos; la prueba
> `tests/test_grafo.py` verifica que ese dibujo contenga cada punto HITL. Los diagramas de abajo son la versión
> comentada, con nombres de negocio y la leyenda HITL (`docs/grafo_langgraph.html`).

Leyenda: 🧍 = punto HITL (una persona decide o actúa) · ⏸ = `esperar` (LangGraph `interrupt`) · ⏱ = reloj simulado.

## 1. Grafo padre: supervisor híbrido (`graphs/supervisor.py`)

```mermaid
flowchart TD
    S([START]) --> ORQ[orquestador<br/>clasifica intención · plan multi-intención]
    ORQ -->|reserva| AG01[[ag01 · subgrafo AG-01]]
    ORQ -->|crédito| AG02[[ag02 · subgrafo AG-02]]
    ORQ -->|consulta general| GEN[general<br/>tool calling + RAG]
    ORQ -->|/investigar · personal| ANA[analista<br/>Deep Agent]
    ORQ -->|intención por aclarar| E([END])
    AG01 --> COO[coordinador<br/>ejecuta el plan · comparte el VIN]
    AG02 --> COO
    COO -->|siguiente tarea del plan| AG02
    COO -->|varias tareas terminadas o reserva no concretada| SIN[sintesis<br/>LLM + guardián de hechos]
    COO -->|una sola tarea| E
    GEN --> E
    ANA --> E
    SIN --> E
```

Checkpointer: `SqliteSaver` (local) · `InMemorySaver` · `PostgresSaver` (variable `CHECKPOINTER`). Cada conversación
es un `thread_id`.

## 2. Subgrafo AG-01 · Atender la consulta de reserva (`graphs/reserva.py`)

```mermaid
flowchart TD
    S([START]) --> EX[r_extraer]
    EX --> VA{r_validar<br/>¿consulta válida?}
    VA -->|faltan datos| W1[/⏸ esperar · cliente<br/>datos_reserva/]
    W1 --> EX
    VA -->|sí| REG[r_registrar · CRM]
    REG --> ORQ{r_orquestar}
    ORQ -->|fallo del orquestador| M1([🧍 END · Derivado a atención manual<br/>alerta al asesor])
    ORQ -->|Send ×4 sedes| DISP[r_disp · A1<br/>⏱ 30 s por sede]
    ORQ -->|Send| PRE[r_precio · A2 RAG]
    ORQ -->|Send| ACU[r_acuse · A4]
    DISP --> CON{r_consolidar<br/>¿hay disponibilidad?}
    PRE --> CON
    ACU --> CON
    CON -->|fallo o 30 s| W2[/⏸ 🧍 esperar · asesor/jefe<br/>hitl_disponibilidad/]
    W2 --> HD[r_hitl_disp]
    HD -->|VIN disponible| BLO
    HD -->|sin stock| ALT
    CON -->|sí| BLO{r_bloquear<br/>¿bloqueo atómico?}
    CON -->|no| ALT{r_alternativa · A3<br/>¿alternativa?}
    ALT -->|fallo del agente| W3[/⏸ 🧍 esperar · asesor/jefe<br/>hitl_alternativa/]
    W3 --> HA[r_hitl_alt]
    HA -->|VIN| BLO
    HA -->|ninguna| E1([END · sin stock ni alternativa])
    ALT -->|sí| BLO
    ALT -->|no| E1
    BLO -->|otro cliente lo reservó| E2([END · reservado por otro cliente])
    BLO -->|ok| DES{r_descuento<br/>¿supera 5 %?}
    DES -->|no| PRO[r_propuesta · A4]
    DES -->|sí| W4[/⏸ 🧍 esperar · jefe<br/>hitl_descuento · ⏱ recordatorio 4 h/]
    W4 --> HDE[r_hitl_desc]
    HDE -->|aprueba / rechaza → tope 5 %| PRO
    PRO --> W5[/⏸ esperar · cliente<br/>respuesta_propuesta · ⏱ 12 h recordatorio · 24 h vence/]
    W5 --> RES{r_respuesta<br/>¿confirma?}
    RES -->|sí| OK([r_confirmar → END · Reserva confirmada])
    RES -->|no o vence 24 h| LIB([r_liberar → END · reserva liberada])
```

## 3. Subgrafo AG-02 · Gestionar el expediente de crédito (`graphs/credito.py`)

```mermaid
flowchart TD
    S([START]) --> EX[c_extraer]
    EX --> VA{c_validar<br/>¿contrato válido?}
    VA -->|faltan datos| W1[/⏸ esperar · cliente<br/>datos_credito/]
    W1 --> EX
    VA -->|sí| ID{c_idempotencia<br/>¿duplicado?}
    ID -->|sí| E1([END · Duplicado detectado])
    ID -->|no| VE{c_vehiculo<br/>¿disponible?}
    VE -->|no| E2([END · vehículo no disponible])
    VE -->|sí| REG[c_registrar · CRM]
    REG --> ORQ{c_orquestar}
    ORQ -->|fallo del orquestador| M1([🧍 END · Derivado a gestión manual])
    ORQ -->|Send × documento| DOC[c_doc · A5<br/>⏱ 3 min por documento]
    ORQ -->|Send| ACU[c_acuse · A8]
    DOC --> CON{c_consolidar<br/>¿evidencia suficiente?}
    ACU --> CON
    CON -->|fallo, 3 min o DNI no coincide| W2[/⏸ 🧍 esperar · analista<br/>hitl_datos/]
    W2 --> HD[c_hitl_datos] --> DEC
    CON -->|sí| DEC{c_decidir · A6<br/>¿crítica o baja confianza?}
    DEC -->|sí, sin entidad elegible o fallo| W3[/⏸ 🧍 esperar · analista<br/>hitl_decision/]
    W3 --> HDC[c_hitl_dec] --> ENV
    DEC -->|no| ENV{c_enviar · A7<br/>3 intentos}
    ENV -->|reintentos agotados| M2([🧍 END · Derivado a gestión manual<br/>alerta al equipo técnico])
    ENV -->|ok| RES{c_respuesta<br/>¿qué resolvió la entidad?}
    RES -->|aún no responde| W4[/⏸ esperar · reloj<br/>espera_entidad · ⏱ 10 días/]
    W4 --> EE[c_espera_entidad]
    EE -->|10 días| M3([🧍 END · Seguimiento manual iniciado])
    RES -->|aprobada| OK([END · Crédito aprobado])
    RES -->|rechazada| NO([END · Crédito rechazado])
    RES -->|falta un documento| W5[/⏸ esperar · cliente<br/>documento_adicional · ⏱ 3 días/]
    W5 --> DA[c_doc_adicional]
    DA -->|documento válido| ENV
    DA -->|3 días| M4([🧍 END · Expediente escalado al asesor])
```

## 4. Cómo está implementado el HITL en LangGraph

| Pieza | Dónde |
|---|---|
| Pausa: `interrupt(st["espera"])` en el nodo genérico `esperar` | `graphs/state.py:93` |
| Reanudación: `Command(resume=...)` con el siguiente mensaje del chat o `/avanzar` (reloj) | `chat.py` |
| Retorno al nodo que pidió la espera: arista condicional `volver` | `graphs/state.py:100` |
| Quién puede reanudar: `espera.roles` + `politica.puede(rol, permiso)` | cada nodo `r_hitl_*` / `c_hitl_*` |
| Permisos por rol | `configs/policy.yaml` → `permisos` |
| Estado persistente durante la espera: checkpointer + `thread_id` | `graphs/supervisor.py` · `checkpointer()` |
| Supervisor humano que corrige el estado: `/corregir` → `update_state` | `chat.py` |

Hay dos formas de HITL en el código:
- **HITL con pausa** (`interrupt`): el grafo se detiene y la misma conversación continúa cuando la persona responde.
- **HITL por derivación**: el flujo termina con un desenlace "manual", envía una alerta (`crm.alerta`) y la persona
  continúa fuera del sistema. Así se modelan las tareas humanas que en el BPMN llevan directo a un evento de fin.

## 5. Comparación de los HITL con los BPMN TO-BE

### AG-01 · Atender la consulta de reserva (carril «Asesor comercial y Jefe de ventas»)

| BPMN TO-BE (tarea `«user · HITL»`) | Disparador en el BPMN | LangGraph | Rol en `policy.yaml` | ¿Consistente? |
|---|---|---|---|---|
| `hOrq` Atender la consulta de forma manual | error de frontera «Fallo del orquestador» → fin «Derivado a atención manual» | `r_orquestar` (`ORQUESTADOR_FALLA`) → alerta al asesor → END con el mismo desenlace | `atencion_manual: [asesor, jefe, analista]` | ✅ (derivación) |
| `hFallo` Resolver a mano la disponibilidad | error «Fallo del agente» y temporizador «30 s sin respuesta» en A1 | `r_consolidar` → `esperar` (`hitl_disponibilidad`) → `r_hitl_disp`; `timeout_disponibilidad_s: 30` | `resolver_disponibilidad: [asesor, jefe]` | ✅ |
| `hAlt` Proponer la alternativa a mano | error «Fallo del agente» en A3 → «¿Existe una alternativa?» | `r_alternativa` → `esperar` (`hitl_alternativa`) → `r_hitl_alt` (VIN → bloquear; «ninguna» → fin sin stock) | `proponer_alternativa: [asesor, jefe]` | ✅ |
| `hDesc` Autorizar o rechazar el descuento especial | «¿El descuento supera el umbral?» = Sí; temporizador de frontera **sin interrupción** «4 h» → recordatorio al jefe | `r_descuento` (umbral 5 %) → `esperar` (`hitl_descuento`) → `r_hitl_desc`; recordatorio a las 4 h; rechazo → descuento máximo del sistema | `autorizar_descuento: [jefe]` | ✅ |

Esperas del cliente (no son HITL del personal, pero el BPMN las modela):

| BPMN | LangGraph | ¿Consistente? |
|---|---|---|
| «¿Consulta válida?» No → pedir datos → fin «Consulta en espera de los datos del cliente» | `r_validar` → `esperar` (`datos_reserva`) → `r_extraer` | ⚠️ equivalente: el BPMN cierra la instancia y el cliente inicia otra; el grafo la deja en pausa y la retoma con el mismo `thread_id` |
| Compuertas de eventos: respuesta del cliente / 12 h → recordatorio / 24 h → liberar | `r_propuesta` → `esperar` (`respuesta_propuesta`) → `r_respuesta`; `recordatorio_cliente_h: 12`, `plazo_respuesta_h: 24` | ✅ |

### AG-02 · Gestionar el expediente de crédito (carril «Analista de créditos y Asesor comercial»)

| BPMN TO-BE (tarea `«user · HITL»`) | Disparador en el BPMN | LangGraph | Rol en `policy.yaml` | ¿Consistente? |
|---|---|---|---|---|
| `hOrq` Gestionar el expediente de forma manual | error «Fallo del orquestador» → fin «Derivado a gestión manual» | `c_orquestar` → END con el mismo desenlace | `atencion_manual` | ✅ (derivación) |
| `hFallo` Revisar y corregir a mano los datos | error «Fallo del agente» y temporizador «3 min» en A5 → «Datos corregidos» | `c_consolidar` → `esperar` (`hitl_datos`) → `c_hitl_datos` → `c_decidir`; `timeout_extraccion_s: 180` | `corregir_datos: [analista]` | ✅ con una diferencia: el código **además** escala cuando el DNI de los documentos no coincide con el de la solicitud (ver observación 1) |
| `hDec` Validar la decisión crítica o de baja confianza | «¿Decisión crítica o de baja confianza?» = Sí y error «Fallo del agente» en A6 | `c_decidir` → `esperar` (`hitl_decision`) → `c_hitl_dec` → `c_enviar`; crítica = monto > S/ 120 000; baja confianza = umbral `entidad` | `validar_decision_credito: [analista]` | ✅ (el código también lo activa si ninguna entidad es elegible, que es un caso de baja confianza) |
| `hTec` Enviar el expediente a mano y alertar al equipo técnico | error «Reintentos agotados» (3 intentos cada 5 min) | `c_enviar` → alerta a `equipo_tecnico` → END «Derivado a gestión manual» | `envio_manual: [analista]` | ✅ (derivación) |
| `hSeg` Hacer seguimiento manual con la entidad | temporizador «10 días sin respuesta» | `c_espera_entidad` → alerta al analista → END «Seguimiento manual iniciado»; `espera_entidad_dias: 10` | analista | ✅ (derivación) |
| `hEsc` Escalar al asesor: el cliente no envió el documento | temporizador «3 días» tras pedir el documento | `c_doc_adicional` → alerta al asesor → END «Expediente escalado al asesor»; `espera_documento_dias: 3` | asesor | ✅ (derivación) |

### HITL del código que no están en los BPMN

Están fuera de los dos procesos y no contradicen los diagramas:

| Punto | Quién | Dónde |
|---|---|---|
| Aclaración de intención cuando la confianza es baja (el supervisor pregunta en vez de adivinar) | cliente | `supervisor.orquestador` · umbrales `intencion` |
| `/corregir campo valor`: un supervisor humano sobrescribe el estado (`update_state`) | asesor, jefe, analista | `chat.py` · permiso `corregir_estado` |
| Plan multi-intención (reserva → crédito): el crédito solo se inicia si el cliente confirma la reserva | cliente | `supervisor.coordinador` |
| `/investigar` (analista virtual, solo lectura) | asesor, jefe, analista | `supervisor.analista` |

## 6. Observaciones

1. **Crédito, DNI que no coincide.** `c_consolidar` deriva a `hitl_datos` cuando el DNI de un documento no es el de
   la solicitud (`decide_booleano("evidencia_suficiente")`). El BPMN solo muestra «Fallo del agente» y «3 min».
   Conviene agregar al BPMN una compuerta «¿Evidencia suficiente?» o anotar esa condición en la tarea `hFallo`.
2. **Alternativa de baja confianza.** `policy.yaml` define el umbral `alternativa`, pero `r_alternativa` no manda a
   revisión humana cuando la confianza es baja: sigue a la propuesta, y el cliente decide al confirmar. El BPMN
   tampoco lo pide, así que es consistente; queda como mejora posible si el negocio lo quiere.
3. **Esperas del cliente por datos faltantes.** En el BPMN terminan la instancia («Consulta/Solicitud en espera de
   los datos del cliente»); en LangGraph es una pausa (`interrupt`) que conserva el estado. El resultado de negocio
   es el mismo, y la pausa evita que el cliente repita lo que ya dijo.
4. **Tareas humanas que terminan el proceso** (`hOrq`, `hTec`, `hSeg`, `hEsc`) se implementan como derivación con
   alerta y desenlace, sin `interrupt`, porque en el BPMN esas tareas desembocan en un evento de fin.
5. **Permisos.** Los roles de cada punto coinciden con los carriles de los BPMN: el jefe autoriza descuentos; asesor
   o jefe resuelven disponibilidad y alternativa; el analista corrige datos, valida la entidad y envía a mano; el
   asesor recibe el escalamiento del documento.

## 7. Cómo verlo en vivo (sin el modelo entrenado)

```powershell
.venv\Scripts\activate
$env:PYTHONPATH="src"
python -m pytest tests/test_reserva.py tests/test_credito.py -v   # recorre cada punto HITL con el modelo simulado
uvicorn autoland.api.main:app --port 8000                          # chat: /rol jefe, /rol asesor, /rol analista, /avanzar 4h
```

Los diagramas Mermaid de este archivo se ven en VS Code (vista previa de Markdown), en GitHub o en https://mermaid.live.
