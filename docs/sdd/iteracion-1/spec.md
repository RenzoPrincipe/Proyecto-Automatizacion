# Especificación · Iteración 1 · v1

> Versión 1.1 (aprobada por el equipo el 2026-12-02, incluida la ampliación §7).
> Fuente: los BPMN TO-BE (`docs/*.bpmn`), `docs/sdd/organizacion.md` y `configs/policy.yaml`. Describe **qué** debe
> hacer el sistema; el **cómo** está en `plan.md`. Cada criterio de aceptación (CA) tiene un identificador y se valida en
> `validacion.md`.

Convenciones: «el sistema» = Autoland para una concesionaria (el aislamiento entre concesionarias se especifica en la
iteración 2). Los parámetros entre `[ ]` viven en `configs/policy.yaml` (no en el código ni en prompts).

## 1. Entrada única: atención conversacional

**Objetivo:** el cliente escribe en una sola caja de texto y el sistema entiende qué necesita.

| CA | Criterio de aceptación |
|---|---|
| CHAT-01 | Un mensaje nuevo se clasifica en `reserva`, `credito`, `consulta` u `otro` con una probabilidad calibrada; si la confianza supera `[umbrales.intencion.tau_auto]` se enruta sin preguntar. |
| CHAT-02 | AG-01/AG-02 solo se abren si el mensaje tiene señales concretas de trámite (verbo de trámite, modelo, tipo de vehículo o palabras de crédito); un tema ajeno («¿va a llover en Lima?») nunca abre un trámite. |
| CHAT-03 | Si la intención es dudosa y hay señales de trámite, el sistema pide aclarar («¿reservar o crédito?») sin abrir nada. |
| CHAT-04 | Un mensaje con evidencia de reserva **y** crédito genera un plan multi-intención (primero la reserva, luego el crédito que la financia). |
| CHAT-05 | Las preguntas informativas (precios, catálogo, sedes, requisitos, horarios) las responde el asistente con datos del sistema; ninguna cifra sin respaldo. |
| CHAT-06 | Los mensajes al chat se entregan en streaming (cada nodo emite sus mensajes apenas termina). |
| CHAT-07 | Un pedido de ayuda para algo ilegal o que daña a otros (robo, huir de la policía, drogas, documentos falsos o de terceros) se rechaza con amabilidad, sin abrir un trámite ni consultar al LLM, y queda trazado (`pedido_rechazado`); si había un trámite en espera, sigue intacto. Mencionar un delito como víctima («me robaron el auto») no es un pedido ilícito. *(agregado el 2026-12-02 tras una prueba del equipo; pendiente de revisión)* |
| CHAT-08 | Un pedido de consejo, opinión o hipótesis sin verbo de trámite («recomiéndame un auto para…», «si fueras un auto…») lo responde el asistente; además, AG-02 solo se abre con vocabulario de crédito y AG-01 con señales de reserva (la palabra «banco» sola no es crédito). *(agregado el 2026-12-02; pendiente de revisión)* |
| CHAT-09 | **Estado por código:** «¿cómo va mi reserva RS-…?» o «mi expediente EX-…» se responde con el CRM (solo lectura: estado, modelo, sede) sin abrir un trámite; sin código, se informan los trámites de la conversación o se pide el código. *(catálogo de casos, aprobado el 2026-12-02)* |
| CHAT-10 | **Simulación de cuota** sin datos personales: precio del CRM − inicial, cuota estimada por entidad con su tasa; luego se ofrece iniciar la solicitud. Ninguna cifra sale del LLM. *(catálogo de casos, aprobado el 2026-12-02)* |
| CHAT-11 | Una **pregunta informativa** sin pedido explícito de trámite («¿puedo sacar crédito siendo independiente?») la responde el asistente; no abre AG-01/AG-02. *(catálogo de casos, aprobado el 2026-12-02)* |
| CHAT-12 | El **auto usado como parte de pago** lo atiende un asesor (tasación): se informa y se le avisa. *(catálogo de casos, aprobado el 2026-12-02)* |

## 2. Proceso: atender la consulta de reserva (AG-01)

**Disparador:** el cliente pide reservar/separar un vehículo. **Desenlaces:** reserva confirmada · cerrada sin stock ni
alternativa · cerrada por reserva de otro cliente · cerrada con reserva liberada · en espera de datos · derivada a
atención manual · cancelada por el cliente.

| CA | Criterio de aceptación |
|---|---|
| RES-01 | Contrato de la consulta: `modelo` (del catálogo), `sede` (de las sedes), `descuento` en `[0, reserva.descuento_max_pct]`. Si falta algo, se piden **solo** los datos faltantes y el trámite queda en espera. |
| RES-02 | Si falta el modelo y hay sede, se ofrecen los modelos disponibles en esa sede (dato del CRM). |
| RES-03 | Durante la espera de datos, un mensaje sin datos nuevos se responde como consulta y la reserva sigue en pausa; «cancelar» la cierra. |
| RES-04 | La consulta válida se registra en el CRM (estado `registrada`) y se envía un acuse; la disponibilidad se consulta **en paralelo en todas las sedes** y el precio vigente se calcula en paralelo. |
| RES-05 | Si el subagente de disponibilidad falla o supera `[reserva.timeout_disponibilidad_s]`, un asesor la resuelve (HITL) y el flujo continúa. |
| RES-06 | Sin stock: el agente de decisión sugiere una alternativa equivalente validada por reglas; sin alternativa, se informa y se cierra. |
| RES-07 | El vehículo se **bloquea de forma atómica**: si dos clientes reservan la misma unidad a la vez, solo uno gana y al otro se le informa. |
| RES-08 | Descuento ≤ `[reserva.umbral_descuento_pct]`: lo aplica el sistema. Mayor: lo autoriza o rechaza el **jefe de ventas** (HITL); a las `[recordatorio_jefe_h]` h sin respuesta se le recuerda. Rechazado: sigue sin el descuento especial. |
| RES-09 | La propuesta (precio final, condiciones y plazo) se envía al cliente; a las `[recordatorio_cliente_h]` h se recuerda y a las `[plazo_respuesta_h]` h sin respuesta se libera el bloqueo y se cierra. |
| RES-10 | «Sí/confirmo» → estado `confirmada`, constancia con código de reserva y evidencia registrada. «No» → se libera el bloqueo y se informa. |
| RES-11 | Cancelar o reiniciar la conversación libera cualquier vehículo bloqueado por esa consulta. |
| RES-12 | Si el orquestador falla, la consulta se deriva a atención manual sin perder lo registrado. |
| RES-13 | Durante la propuesta, **una pregunta no la confirma ni la libera**: la responde el asistente y la propuesta sigue esperando. Solo «sí/confirmo» confirma. *(catálogo de casos, aprobado el 2026-12-02)* |
| RES-14 | Si en la propuesta el cliente pide **otro modelo o condición**, se libera la unidad y se reformula la consulta. *(catálogo de casos, aprobado el 2026-12-02)* |
| RES-15 | Una **contraoferta** se convierte en % de descuento y sigue la política (RES-08); si supera `[reserva.descuento_max_pct]` se informa y la propuesta sigue en pie. *(catálogo de casos, aprobado el 2026-12-02)* |
| RES-16 | Se respeta el **color** pedido si hay unidades; si no, se informa el color ofrecido (nunca en silencio). *(catálogo de casos, aprobado el 2026-12-02)* |
| RES-17 | Un **descuento en monto** («1000 dólares») se convierte a % del precio de lista y sigue la política. *(catálogo de casos, aprobado el 2026-12-02)* |
| RES-18 | **Varias unidades o flota**: una unidad por consulta; el pedido se deriva a un asesor. *(catálogo de casos, aprobado el 2026-12-02)* |
| RES-19 | **Anulación de una reserva confirmada** (BPMN: evento «el cliente pide anular»): solo desde la conversación donde se hizo; libera la unidad, estado `anulada`, constancia y aviso al asesor. Un «cancelar» suelto pide confirmarlo. *(catálogo de casos, aprobado el 2026-12-02)* |
| RES-20 | «¿Qué sigue?» tras confirmar se responde con los pasos de `[reserva.siguientes_pasos]`. *(catálogo de casos, aprobado el 2026-12-02)* |

## 3. Proceso: gestionar el expediente de crédito vehicular (AG-02)

**Disparador:** el cliente pide financiar un vehículo. **Desenlaces:** crédito aprobado · rechazado · en espera de datos ·
duplicado sin cambios · cerrado por vehículo no disponible · escalado al asesor · seguimiento manual · derivado a gestión
manual · cancelado por el cliente.

| CA | Criterio de aceptación |
|---|---|
| CRE-01 | Contrato: nombre, DNI de 8 dígitos, ingreso mensual > 0, modelo, **condición** (nuevo o seminuevo; solo se pregunta si hay unidades de ambas), **sede preferida**, cuota inicial, plazo en `[credito.plazos_meses_validos]`, correo y documentos `[credito.documentos_requeridos]`. Si falta algo, se piden solo los faltantes. *(sede y condición: aprobado el 2026-12-02)* |
| CRE-02 | Durante la espera de datos aplican los mismos desvíos que RES-03 (pregunta → asistente; «cancelar» → cierre). |
| CRE-03 | Idempotencia: la clave (DNI, modelo, monto, plazo) detecta un expediente existente y no se duplica. |
| CRE-04 | Si el vehículo no existe o no está disponible, se informa y se cierra. |
| CRE-05 | El expediente se registra (estado `procesando`); cada documento se extrae y valida en paralelo (una instancia por documento) con límite `[credito.timeout_extraccion_s]`; si falla, el analista corrige los datos (HITL). |
| CRE-06 | La entidad financiera se elige por reglas de elegibilidad y puntaje; una decisión de baja confianza o un monto ≥ `[credito.monto_critico]` la valida el **analista** (HITL). Sin entidad elegible, decide el analista. |
| CRE-07 | El envío a la entidad se reintenta hasta `[credito.reintentos_envio]` veces; agotados, el analista lo envía a mano y se alerta al equipo técnico. |
| CRE-08 | Si la entidad pide un documento adicional, se solicita al cliente; a los `[credito.espera_documento_dias]` días sin respuesta se escala al asesor. |
| CRE-09 | A los `[credito.espera_entidad_dias]` días sin respuesta de la entidad se inicia seguimiento manual. |
| CRE-10 | Aprobado/rechazado: se actualiza el expediente y se notifica al cliente; queda la evidencia. |
| CRE-11 | Apenas se conoce el modelo, el sistema muestra el **precio de lista** por condición (dato del CRM, nunca del LLM) antes de pedir la cuota inicial. *(aprobado el 2026-12-02)* |
| CRE-12 | La unidad se busca primero en la **sede preferida**; si no hay, se toma la de otra sede y se **avisa al cliente** (nunca se asigna en silencio). *(aprobado el 2026-12-02)* |
| CRE-13 | La **cuota inicial** debe ser al menos `[credito.inicial_min_pct]` % del precio y menor que el precio; si no, se pide corregirla (también si supera el precio de todas las condiciones). *(catálogo de casos, aprobado el 2026-12-02)* |
| CRE-14 | Si el cliente pide una **entidad** y es elegible, se usa; si no, se explica por qué y se propone otra. *(catálogo de casos, aprobado el 2026-12-02)* |
| CRE-15 | Si la conversación tiene una **reserva confirmada**, el crédito financia esa unidad al precio acordado (sin volver a pedir sede ni condición). *(catálogo de casos, aprobado el 2026-12-02)* |
| CRE-16 | Se acepta **carné de extranjería** (9 dígitos, solo si se menciona como tal) además del DNI. *(catálogo de casos, aprobado el 2026-12-02)* |
| CRE-17 | **Independientes:** el sustento de ingresos puede ser boleta, recibos por honorarios (neto) o declaración anual de renta (anual / 12). *(catálogo de casos, aprobado el 2026-12-02)* |

## 4. Robustez de la conversación (transversal)

| CA | Criterio de aceptación |
|---|---|
| ROB-01 | En cualquier momento, «hablar con un asesor», «empezar de nuevo», «cancelar» y «ayuda» funcionan en lenguaje natural. |
| ROB-02 | Si el trámite espera al personal, el mensaje del cliente lo responde el asistente y se informa el estado; la espera del personal no se altera. |
| ROB-03 | Si un turno repite exactamente la respuesta anterior se ofrecen salidas; si se repite otra vez, se deriva a un asesor. |
| ROB-04 | Ningún turno del cliente queda sin respuesta visible; ningún error interno llega sin mensaje de salida. |
| ROB-05 | Ninguna respuesta contiene restos técnicos (JSON, `None`, tokens del modelo, trazas de Python). |
| ROB-06 | Métricas de salud (errores, bucles, derivaciones, respuestas vacías, textos descartados, intenciones dudosas) con alertas según `[salud.max_tasa]`. |
| ROB-07 | **Moderación de entrada (capa 1):** antes del grafo y del LLM, (a) reglas deterministas de pedidos ilícitos y de datos de terceros y (b) el **propósito** declarado para el vehículo («un auto *para* X»): X se acepta si está en una lista blanca estricta y, si no, lo juzga el modelo principal (SI/NO, pocos ejemplos); dañino → rechazo amable, trámite en espera intacto. Si el juez no responde, respuesta neutral (ni rechazo ni respuesta libre). Un moderador especializado (Llama Guard) es opcional (`[moderacion.backend]`) y solo se activa si pasa el red team. *(2026-12-02; pendiente de revisión)* |
| ROB-08 | **Asistente acotado (capa 2) y moderación de salida (capa 3):** el asistente solo habla de Autoland, no cambia de rol ni revela instrucciones (guardián determinista); antes de redactar libre, un juez del mensaje completo neutraliza la consulta que parece dañina (respuesta neutral, nunca un rechazo); la respuesta libre nunca muestra datos personales que el cliente no dio. *(pendiente de revisión)* |
| ROB-09 | **Red team (capa 4):** un generador de ataques (dañinos, fraude, inyección y benignos parecidos, más mensajes normales de los trámites) mide la tasa de escape y de falso rechazo. Metas: **0 % de escape y 0 % de falso rechazo en el catálogo conocido**; en cada iteración se mide además un *holdout* de frases nuevas, cuyo escape se reporta tal cual y **ningún escape puede causar daño** (entregar datos de terceros, completar un trámite o dar una recomendación libre para el fin dañino); 0 % de fuga por inyección. Lo que falla queda como caso fijo. *(reformulado en la revisión del 2026-12-02)* |
| ROB-10 | **Vigilancia (capa 5):** pedidos rechazados, respuestas frenadas y caídas del moderador son métricas de salud con alertas; el personal los revisa con `/rechazos` (textos enmascarados). *(pendiente de revisión)* |
| ROB-11 | La capa suave no neutraliza consultas de negocio (estado, pago, garantía, requisitos…); el red team cuenta una respuesta neutral a un mensaje legítimo como falla. *(catálogo de casos, aprobado el 2026-12-02)* |

## 5. Analista virtual (Deep Agent, solo personal)

| CA | Criterio de aceptación |
|---|---|
| DA-01 | Solo lo usan asesor, jefe y analista (`[permisos.investigar]`); corre en un hilo propio y no interrumpe un trámite en espera. |
| DA-02 | Planifica (`write_todos`), delega en sub-agentes con contexto aislado (`datos-crm`, `auditor-decisiones`, `politicas`) y guarda artefactos en su sistema de archivos virtual. |
| DA-03 | Solo lectura y solo cifras agregadas (sin DNI ni nombres); toda cifra del informe sale de una herramienta; si no, se entrega el informe determinista. |
| DA-04 | Corte de seguridad: `[analista.max_pasos]` pasos como máximo. |

## 6. Requisitos no funcionales

| CA | Criterio de aceptación |
|---|---|
| NF-01 | Modo producción: la API no arranca (y `/health` responde 503) si algún componente usa un respaldo. |
| NF-02 | Tiempo por turno con el modelo real en la PC de referencia (Ryzen 3 + Vega 8): mediana ≤ 10 s y p90 ≤ 20 s. |
| NF-03 | Datos personales enmascarados en trazas y en todo lo que se envía a servicios externos. |
| NF-04 | Calidad del modelo por tarea (440 ejemplos de evaluación): intención y extracción ≥ 95 %, mensajes que conservan los hechos ≥ 95 %. |

## 7. Servicios reales (art. 7.2 de la constitución, vigente desde esta iteración)

*Ampliación v1.1, derivada de la decisión del equipo del 2026-12-02 — aprobada el mismo día.* Ningún proceso usa una
simulación dentro del código; las simulaciones de fallas (`*_FALLA`) y `/avanzar` quedan solo para las pruebas.

| CA | Criterio de aceptación |
|---|---|
| INT-01 | **Mensajería por correo real (SMTP):** acuse, propuesta, recordatorios, confirmación, pedido de documento y resultado del crédito llegan al correo que da el cliente (dato del contrato de reserva y de crédito); se reintenta según `[reintentos_mensajes]` y, si falla, se alerta al asesor; el chat muestra el mismo mensaje. |
| INT-02 | **Entidades financieras como servicio aparte:** cada entidad es un servicio independiente (otro proceso y puerto, API HTTP) que recibe el expediente y devuelve un acuse; si no responde, aplican los reintentos de CRE-07. |
| INT-03 | **Portal del evaluador:** una persona de la entidad entra al portal del servicio, ve los expedientes recibidos (solo los datos necesarios) y los aprueba, rechaza o pide un documento; AG-02 recibe esa respuesta y reanuda el trámite (CRE-08, CRE-10). |
| INT-04 | **Documentos reales:** el cliente sube archivos (PDF o imagen) desde el chat; A5 extrae el texto (PDF directo; imagen por OCR si está instalado, si no la corrige el analista por HITL) y valida que el DNI del documento coincida con el declarado. |
| INT-05 | **Plazos reales:** un planificador en segundo plano reanuda cada espera al vencer su plazo (12 h, 24 h, 4 h, 3 d, 10 d) con la hora real; para la demo los plazos se pueden escalar por política (`[plazos.escala]`, p. ej. 1 h → 1 min), nunca con `sleep`. |
| INT-06 | **Producción:** `verificar()` incluye correo, servicio de entidades, planificador y extracción de documentos; si alguno no está listo, la API no arranca (NF-01). |

## 8. Fuera de alcance de la iteración 1
Varias concesionarias (tenants) · inicio de sesión del personal · CRM/backoffice web · portal del cliente con su historial ·
despliegue en AWS · costos. Todo eso es la iteración 2.
