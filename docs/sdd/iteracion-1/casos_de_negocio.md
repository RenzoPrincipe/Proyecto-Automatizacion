# Catálogo de casos de negocio · Iteración 1 · propuesta

> Origen: el equipo pidió «imaginar muchos más casos» después de que una solicitud de crédito no preguntara la sede ni
> mostrara el precio (resuelto con CRE-01/11/12). Se probaron **24 recorridos de clientes con el modelo real**
> (`2026-12-02`); cada fila cita lo que el sistema respondió. Estado: **revisado por el equipo el 2026-12-02**: se corrigen A1–A16; de la parte B se agrega al BPMN la anulación de reservas (B1) y las ramas de la propuesta (A1–A3); B2–B4 quedan resueltos sin proceso BPMN propio (estado y simulación como consultas; rechazo con alternativas fuera de alcance). C1 y C2 entran al alcance; C3 y C4 los atiende un asesor; C5 = 10 %.

## A. Errores: el sistema hace algo incorrecto (corregir)

| # | Caso (lo que escribió el cliente) | Lo que hizo el sistema | Lo que debe hacer | Cambia BPMN |
|---|---|---|---|---|
| A1 | Con la propuesta abierta: «¿y cuánto tiempo de garantía tiene?» | **Confirmó la reserva** (RS-FFC2AA) | Una pregunta no confirma: la responde el asistente y la propuesta sigue esperando; solo «confirmo / sí» confirma (desvíos en la espera de la propuesta) | Sí (reserva) |
| A2 | Con la propuesta abierta: «mejor quiero el Tucson» | Liberó el Yaris y cerró | Liberar el Yaris **y abrir la consulta del Tucson** con la misma sede | Sí (reserva) |
| A3 | Con la propuesta abierta: «¿me lo dejas en 13 mil dólares?» | Liberó la reserva | Contraoferta = pedido de descuento: dentro del umbral lo aplica el sistema; si no, lo decide el jefe (HITL) y la propuesta sigue | Sí (reserva) |
| A4 | Crédito con inicial de S/ 200 000 para un Yaris de S/ 55 275 | **«Aprobado, cuota S/ 0.00»** | La inicial debe ser menor que el precio y al menos `[credito.inicial_min_pct]` del precio; si no, se pide corregirla | Sí (crédito: validar contrato contra el precio) |
| A5 | Crédito con inicial 0 | Aprobado al 38 % del ingreso | Igual que A4 (inicial mínima) | Sí |
| A6 | «quiero crédito **con Caja Moche**…» | Eligió Banco Andino en silencio | Si la entidad pedida es elegible, se usa; si no, se explica por qué y se propone otra | Sí (crédito: preferencia del cliente en A6) |
| A7 | «quiero reservar un Yaris **rojo**» | Ofreció uno blanco sin decirlo | Preferir el color; si no hay, decirlo y ofrecer el más cercano | No (regla en A1/A2) |
| A8 | «reservar un Tucson con **1000 dólares** de descuento» | Ignoró el descuento | Convertir el monto a % del precio y aplicar la política de descuentos | No |
| A9 | «quiero reservar **dos** Yaris para mi empresa» | Reservó uno en silencio | Una unidad por reserva: decirlo y ofrecer un asesor para flota (o, si el equipo decide, reservas múltiples — ver C4) | No |
| A10 | «¿cómo va mi crédito? mi expediente es EX-12345» · «ayer reservé un Tucson, ¿sigue separado?» | **Abrió un trámite nuevo** pidiendo todos los datos | Consulta de estado por código (RS-… / EX-…): lectura del CRM, sin abrir trámites; sin código, pedirlo | Sí (transversal) |
| A11 | «quiero dejar mi auto usado como parte de pago» · «¿cómo va mi reserva RES-1234?» | Respuesta genérica «cuéntame tu presupuesto…» (la capa suave de moderación lo tomó por sospechoso) | Responder lo que preguntó. El red team debe contar como falla una respuesta neutral a un mensaje legítimo (hoy solo cuenta rechazos) | No |
| A12 | Reserva confirmada → «ahora quiero financiar ese Yaris que reservé» | Abrió un crédito nuevo sin vincular la reserva | Financiar **esa** unidad al precio acordado (como ya hace el plan multi-intención en un solo mensaje) | Sí (crédito: origen desde una reserva) |
| A13 | Reserva confirmada → «ya no quiero la reserva, cancélala» | «No tienes ningún trámite en curso» | Cancelar una reserva confirmada: liberar la unidad, estado `cancelada`, constancia | Sí (reserva: nuevo evento de cancelación) |
| A14 | «¿cuánto pagaría al mes por un Corolla a 48 meses con 20 mil de inicial?» | Abrió la solicitud pidiendo DNI, ingreso y documentos | **Simulación** sin datos personales: cuota estimada por entidad con el precio del CRM; luego ofrecer iniciar la solicitud | Sí (crédito: simulación previa) |
| A15 | «soy independiente, no tengo boleta, ¿puedo sacar crédito?» | Abrió la solicitud pidiendo la boleta | Es una pregunta: responder requisitos (y ver C2) | No |
| A16 | Reserva confirmada → «¿y ahora qué sigue? ¿dónde pago?» | Habló de documentos de crédito (fuera de contexto) | Explicar los siguientes pasos de la reserva confirmada (código, sede, plazo para acercarse, pago) desde la política | No (dato de política) |

## B. Procesos que faltan en los BPMN (agregar)

| # | Proceso | Propuesta |
|---|---|---|
| B1 | Cancelación de una reserva confirmada (A13) | Evento «el cliente cancela» en la reserva confirmada → liberar unidad → constancia de anulación |
| B2 | Consulta de estado (A10) | Proceso transversal de solo lectura por código de reserva o expediente |
| B3 | Simulación de cuota (A14) | Subproceso previo al expediente: precio del CRM + entidades elegibles → cuota estimada; sin datos personales |
| B4 | Crédito rechazado → alternativas | Hoy el BPMN termina en «rechazado». Propuesta: ofrecer otra entidad elegible, más inicial, mayor plazo o un modelo más económico |
| B5 | Contraoferta en la propuesta (A3) | Volver a la compuerta de descuento desde la espera de la propuesta |

## C. Reglas de negocio que el equipo debe decidir

| # | Caso | Pregunta para el equipo |
|---|---|---|
| C1 | Cliente extranjero con carné de extranjería (9 dígitos) | ¿Se acepta? Hoy solo DNI de 8 dígitos |
| C2 | Trabajador independiente (recibos por honorarios, declaración anual) | ¿Qué documentos reemplazan a la boleta? |
| C3 | Auto usado como parte de pago | ¿Se ofrece? (implica tasación por un asesor) |
| C4 | Varias unidades / flota para empresas | ¿Reserva múltiple o siempre un asesor? |
| C5 | Inicial mínima del crédito | ¿Qué % del precio? (propuesta: 10 %) |

## Evidencia
Sondeo con el modelo real (Ollama, AutolandLLM): 24 recorridos, 34 turnos. Script en el historial de la sesión; los casos
aprobados se convertirán en escenarios permanentes de `governance/conversaciones.py` y en pruebas.
