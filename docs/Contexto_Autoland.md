# Contexto de la empresa: Autoland

> Contexto basado únicamente en los dos diagramas BPMN 2.0 de automatización agéntica (TO-BE): **Atender la consulta de reserva** y **Gestionar el expediente de crédito vehicular**. Sirve de base para generar los datos simulados y entrenar el modelo.

---

## 1. La empresa

**Autoland** es una concesionaria de autos. Sus dos procesos críticos son:

1. **Atender la consulta de reserva** de un vehículo: del primer contacto del cliente a la reserva confirmada.
2. **Gestionar el expediente de crédito vehicular**: del pedido de financiamiento del cliente a la respuesta de la entidad financiera.

Ambos se automatizan con agentes de IA. Las personas intervienen solo en las excepciones y en las decisiones de riesgo (HITL, *human in the loop*).

**Canales de contacto del cliente:** WhatsApp, llamada y visita. El **CRM** de Autoland se simula con Google Sheets.

---

## 2. Actores y agentes

### Personas

| Actor | Área | Qué hace |
|---|---|---|
| Cliente | Externo | Consulta la reserva, pide el crédito, responde a las propuestas y envía documentos |
| Asesor comercial | Ventas / Finanzas | Atiende a mano lo que el agente no resuelve y hace el seguimiento |
| Jefe de ventas | Ventas | Autoriza o rechaza los descuentos especiales |
| Analista de créditos | Finanzas | Corrige datos, valida decisiones críticas y da seguimiento a las entidades |
| Equipo técnico | TI | Recibe la alerta cuando fallan los envíos a la entidad |
| Entidad financiera | Externo | Evalúa el expediente y responde |

### Agentes

| Identificador | Agente | Proceso | Subagentes |
|---|---|---|---|
| **AG-01** | Orquestador de reservas | Reserva | disponibilidad, precio y alternativa |
| **AG-02** | Orquestador de expedientes | Crédito | extracción, decisión y notificación |

Tipos de agente que aparecen en los diagramas:
- **Agente Orquestador:** clasifica la intención o planifica, y activa a los subagentes en paralelo.
- **Agente Conversacional:** envía los mensajes al cliente (acuses, propuestas, recordatorios, avisos).
- **Agente de Automatización:** consulta disponibilidad, calcula el precio, extrae documentos y envía el expediente a la entidad.
- **Agente de Decisión:** sugiere el vehículo alternativo y elige la entidad financiera.

Tipos de tarea: `service` (CRM, reglas, LLM, RAG, trazabilidad), `send` (chat, API), `user` (HITL) y `call` (subagente).

---

## 3. Proceso 1: Atender la consulta de reserva

**Disparador:** el cliente consulta la reserva de un vehículo (WhatsApp, llamada o visita).

### Flujo

1. **El cliente formula la consulta:** modelo, sede preferida, descuento y canal.
2. **Validar el contrato de la consulta** (campos y rangos).
   - Si no es válida, se piden al cliente los datos faltantes y la consulta queda *en espera de los datos del cliente*.
3. **Registrar la consulta en el CRM** (estado: registrada).
4. **El Agente Orquestador** clasifica la intención y activa los subagentes **en paralelo**:
   - El Agente Conversacional envía el **acuse de recepción** al cliente.
   - El Agente de Automatización **consulta la disponibilidad en todas las sedes** (una instancia por sede, en paralelo).
   - El Agente de Automatización **calcula el precio vigente** (lista de precios y condición del vehículo).
   - Si el orquestador falla, el asesor **atiende la consulta de forma manual**.
   - Si el subagente de disponibilidad falla o pasan **30 s sin respuesta**, el asesor **resuelve a mano la disponibilidad** y el flujo continúa.
5. **¿Hay disponibilidad** (sede propia u otra sede)?
   - **No:** el Agente de Decisión sugiere un **vehículo alternativo equivalente** (si falla, el asesor lo propone a mano).
     - Si hay alternativa, el flujo sigue con ella.
     - Si no, se informa al cliente y la consulta se cierra **sin stock ni alternativa**.
   - **Sí:** continúa.
6. **Reservar provisionalmente el vehículo** en el CRM (bloqueo atómico).
   - Si no se logra el bloqueo, se informa que **otro cliente reservó el vehículo** y la consulta se cierra.
7. **¿El descuento supera el umbral del sistema?**
   - **No:** se aplica el descuento dentro del umbral (reglas).
   - **Sí:** el **jefe de ventas** autoriza o rechaza el descuento especial (HITL).
     - Si pasan **4 h sin respuesta**, se le envía un recordatorio.
     - Si lo autoriza, el flujo vuelve al agente; si no, sigue sin el descuento especial.
8. **Enviar la propuesta de reserva** al cliente (precio, condiciones y plazo).
9. **Espera de la respuesta del cliente:**
   - Si pasan **12 h** (mitad del plazo), se envía un **recordatorio automático**.
   - Si pasan **24 h** (plazo total) sin respuesta, se considera que no confirma.
10. **¿El cliente confirma la reserva?**
    - **Sí:** se confirma en el CRM (estado: confirmada), se envía la **constancia de reserva** y se registran las **trazas y la evidencia** de la decisión. Fin: **Reserva confirmada**.
    - **No:** se **libera el bloqueo provisional** del vehículo e informa al cliente que la reserva se cerró. Fin: **Consulta cerrada: reserva liberada**.

### Desenlaces

Reserva confirmada · Consulta cerrada sin stock ni alternativa · Consulta cerrada por vehículo reservado por otro cliente · Consulta cerrada con reserva liberada · Consulta en espera de datos del cliente · Derivado a atención manual.

### Almacenes de datos

CRM Autoland (Google Sheets) · Inventario por sede · Lista de precios · CRM: Inventario y Reservas · Repositorio de trazas y evidencia.

### Reglas del proceso

- Ningún descuento fuera del umbral se aprueba sin validación humana.
- Un vehículo se bloquea al reservarlo y se libera si el cliente no confirma, para no inmovilizarlo.
- Plazos: recordatorio a las 12 h; cierre a las 24 h.
- Los demás agentes (acuse, precio y envíos al cliente) reintentan 3 veces con espera de 5 min; si siguen fallando, se alerta al asesor.

---

## 4. Proceso 2: Gestionar el expediente de crédito vehicular

**Disparador:** el cliente solicita el crédito para el vehículo.

### Flujo

1. **El cliente completa la solicitud** y adjunta los documentos.
2. **Validar el contrato de la solicitud.**
   - Si no es válido, se piden los datos faltantes y la solicitud queda *en espera de los datos del cliente*.
3. **Generar la clave de idempotencia** y **buscar un expediente existente**.
   - Si es un duplicado, se informa que ya existe el expediente. Fin: **Duplicado detectado: sin cambios**.
4. **Verificar el vehículo en el inventario.**
   - Si no existe o no está disponible, se informa al cliente. Fin: **Solicitud cerrada: vehículo no disponible**.
5. **Registrar el expediente** en el CRM (estado: procesando).
6. **El Agente Orquestador** planifica y activa los subagentes **en paralelo**:
   - El Agente Conversacional envía el **acuse de recepción**.
   - El Agente de Automatización **extrae y valida cada documento** (OCR + LLM); una instancia por documento adjunto.
   - Si el orquestador falla, el analista **gestiona el expediente de forma manual**.
   - Si la extracción falla o pasan **3 min sin respuesta**, el analista **revisa y corrige a mano los datos** y el flujo continúa.
7. **El Agente de Decisión evalúa y selecciona la entidad financiera**, usando los criterios de las entidades.
8. **¿Decisión crítica o de baja confianza?**
   - **Sí:** el analista **valida la decisión** (HITL) y el flujo vuelve al agente.
   - **No:** continúa sin intervención.
   - Si el agente de decisión falla, también pasa al analista.
9. **Enviar el expediente a la entidad** (API) y actualizar el CRM.
   - Si el envío falla: **esperar 5 min y reintentar**, máximo **3 intentos**.
   - Si se agotan los reintentos, una persona **envía el expediente a mano** y se alerta al equipo técnico. Fin: **Derivado a gestión manual**.
10. **Espera de la respuesta de la entidad** (se registran la respuesta y la evidencia). Resultado:
    - **Aprobada:** se actualiza el expediente (estado: aprobado) y se notifica al cliente. Fin: **Crédito aprobado**.
    - **Rechazada:** se actualiza el expediente (estado: rechazado) y se notifica al cliente. Fin: **Crédito rechazado**.
    - **Falta un documento:** el Agente Conversacional **solicita el documento adicional** al cliente.
      - Si el cliente lo envía, se **adjunta y valida su esquema** y el expediente se **reenvía a la entidad**.
      - Si pasan **3 días** sin respuesta, se **escala al asesor**. Fin: **Expediente escalado al asesor**.
11. Si pasan **10 días** sin respuesta de la entidad, una persona **hace seguimiento manual**. Fin: **Seguimiento manual iniciado**.

### Desenlaces

Crédito aprobado · Crédito rechazado · Duplicado detectado · Solicitud cerrada por vehículo no disponible · Solicitud en espera de datos del cliente · Expediente escalado al asesor · Seguimiento manual iniciado · Derivado a gestión manual.

### Almacenes de datos

Expedientes (CRM) · Inventario · Criterios de las entidades · Repositorio de trazas y evidencia.

### Reglas del proceso

- Un expediente no se duplica: se usa una **clave de idempotencia**.
- Las decisiones críticas o de baja confianza nunca se envían a la entidad sin validación humana.
- Reintentos de envío a la entidad: 5 min de espera, máximo 3 intentos.
- Los demás agentes (acuse y notificaciones) reintentan 3 veces con espera de 5 min; si siguen fallando, se alerta al analista.
- Estados del expediente: `procesando`, `aprobado` y `rechazado`.

---

## 5. Excepciones y puntos de intervención humana

| Situación | Proceso | Quién interviene |
|---|---|---|
| Falla el orquestador | Ambos | Asesor (reserva) o analista (crédito): atención manual |
| Falla el subagente o pasan 30 s (reserva) / 3 min (crédito) | Ambos | Se resuelve a mano y el flujo continúa |
| Falla el agente de alternativa | Reserva | Asesor propone la alternativa |
| Descuento fuera del umbral | Reserva | Jefe de ventas autoriza o rechaza; recordatorio a las 4 h |
| Decisión crítica o de baja confianza | Crédito | Analista valida y el flujo vuelve al agente |
| Reintentos de envío agotados | Crédito | Persona envía a mano y se alerta al equipo técnico |
| Cliente no envía el documento (3 días) | Crédito | Se escala al asesor |
| Entidad sin respuesta (10 días) | Crédito | Seguimiento manual |

Tras cada revisión humana, el flujo **vuelve al agente** y continúa.

---

## 6. Tareas que debe aprender el modelo

Derivadas de las tareas de los agentes en los diagramas. Formato sugerido: JSONL (instrucción, entrada, salida), con datos ficticios.

| Tarea | Agente | Entrada | Salida |
|---|---|---|---|
| Clasificar la intención | Orquestador | Mensaje del cliente | `reserva`, `crédito` u otra |
| Extraer la consulta | Orquestador | Texto libre | Modelo, sede preferida, descuento y canal |
| Extraer datos de documentos | Automatización | Texto del documento (DNI, comprobante de ingresos) | Campos estructurados en JSON |
| Sugerir una alternativa | Decisión | Modelo no disponible e inventario | Vehículo equivalente y motivo |
| Evaluar y elegir la entidad | Decisión | Datos del expediente y criterios de las entidades | Entidad elegida, motivo y nivel de confianza |
| Redactar mensajes al cliente | Conversacional | Contexto y tipo de mensaje | Mensaje breve, cordial y en español neutro |

Tipos de mensaje que redacta el Agente Conversacional: acuse de recepción, datos faltantes, sin stock ni alternativa, vehículo reservado por otro cliente, propuesta de reserva, recordatorio, constancia de reserva, reserva cerrada, expediente duplicado, vehículo no disponible, documento adicional, crédito aprobado y crédito rechazado.

Pautas para los datos simulados:
- Mezclar los canales (WhatsApp, llamada, visita) y los tonos: formal, coloquial y con errores de ortografía.
- Incluir los casos límite de los diagramas: datos faltantes, sin disponibilidad, descuento fuera del umbral, cliente que no responde, documento faltante, decisión de baja confianza.
- Reservar entre un 10 y un 15 % para evaluación.

---

## 7. Glosario

- **HITL:** intervención humana dentro del flujo.
- **Idempotencia:** enviar dos veces la misma solicitud produce un solo expediente.
- **Contrato de datos:** esquema que valida la solicitud antes de procesarla.
- **Orquestador:** agente que reparte el trabajo a los subagentes y consolida el resultado.
- **Multi-instancia paralela:** una tarea se ejecuta a la vez, una vez por elemento (por sede o por documento).
- **Bloqueo atómico:** reservar el vehículo de modo que dos clientes no puedan reservarlo a la vez.
