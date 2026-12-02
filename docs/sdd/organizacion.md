# Organización y sector · Autoland (escalado a múltiples concesionarias)

> Iteración 1 · v1 · Las cifras marcadas como **supuesto** no son datos verificados: son hipótesis de trabajo del
> equipo, que se usan para dimensionar (y luego, en la iteración 2, para costear) y deben validarse con cada cliente.

## 1. El sector

La venta de vehículos en el Perú la realizan **concesionarias** que representan a una o varias marcas (Toyota, Hyundai,
Kia, Nissan, Suzuki, Mazda…) y operan **varias sedes** en ciudades distintas. Dos procesos concentran el trabajo
operativo y la mayor parte de las oportunidades perdidas:

1. **La consulta de reserva**: el cliente pregunta por un modelo en una sede (WhatsApp, llamada o visita); la concesionaria
   debe verificar stock en todas sus sedes, calcular el precio, ofrecer una alternativa si no hay, bloquear la unidad,
   aprobar descuentos y cerrar la reserva dentro de un plazo.
2. **El expediente de crédito vehicular**: el cliente financia el vehículo con un banco o financiera; la concesionaria
   arma el expediente (datos y documentos), elige la entidad adecuada, lo envía, hace seguimiento y comunica la respuesta.

Problemas típicos del sector (los que motivan la automatización):
- Respuesta lenta fuera de horario o en picos (WhatsApp sin atender), con clientes que se van a la competencia.
- Stock disperso entre sedes y sistemas: el asesor responde «no hay» cuando sí había en otra sede.
- Unidades «separadas» de palabra que nadie libera, o la misma unidad ofrecida a dos clientes.
- Descuentos fuera de política aprobados sin registro.
- Expedientes de crédito incompletos o duplicados, enviados a la entidad equivocada, y semanas sin seguimiento.
- Datos personales (DNI, ingresos, boletas) circulando por canales sin control (Ley 29733 de Protección de Datos Personales).

## 2. La organización: de una concesionaria a una plataforma

**Autoland** deja de ser «una concesionaria con su automatización» y pasa a ser una **plataforma de automatización
agéntica para concesionarias**, ofrecida como servicio (SaaS) a varias empresas del sector. Cada concesionaria cliente es
un **tenant**: comparte el motor (agentes, modelo, orquestación) pero **nunca** sus datos.

| Nivel | Quién | Qué tiene |
|---|---|---|
| **Proveedor** | Autoland (la plataforma) | El motor agéntico (AG-01, AG-02, supervisor, Deep Agent), el modelo AutolandLLM, la infraestructura, el soporte y la operación |
| **Tenant** | Cada concesionaria cliente | Sus sedes, catálogo e inventario, lista de precios, políticas (umbral de descuento, plazos), entidades financieras con convenio, personal y clientes |
| **Usuarios** | Personas de cada concesionaria | Cliente final · asesor comercial · jefe de ventas · analista de créditos · equipo técnico |
| **Externos** | Entidades financieras | Reciben expedientes y responden por su API o portal |

Concesionarias de la demo (iteración 2, **supuesto** de escenario):

| Tenant | Perfil | Marcas | Sedes | Política propia (lo que cambia respecto de la base) |
|---|---|---|---|---|
| **Autoland Norte** | Multimarca regional | Toyota, Hyundai, Kia, Nissan, Suzuki, Mazda | Trujillo, Chiclayo, Piura, Lima | La base: descuento automático hasta 5 %, propuesta válida 24 h, monto crítico S/ 120 000 |
| **Motor Andino** | Monomarca (concesionario oficial) | Hyundai | Arequipa, Cusco | Descuento automático solo hasta 3 % (precios de marca más rígidos); propuesta válida 48 h (clientes de provincia); 2 entidades con convenio |
| **Rueda Segura Seminuevos** | Seminuevos multimarca | Varias (unidades usadas, con inspección) | Lima Norte, Lima Sur | Descuento automático hasta 8 % (más margen de negociación); monto crítico S/ 60 000; plazos de crédito hasta 48 meses; garantía propia de 6 meses |

Los tres nombres son **ficticios** (propuesta de la revisión del 2026-12-02, ajustable por el equipo). Se eligieron
perfiles distintos a propósito: muestran que el mismo motor sirve a negocios diferentes cambiando solo los datos y la
política de cada tenant, no el código.

Por qué una plataforma y no un sistema por concesionaria:
- **El conocimiento es reutilizable**: los procesos de reserva y crédito son casi iguales entre concesionarias; cambian los
  datos y los parámetros (umbral de descuento, plazos, entidades), que viven en la política de cada tenant, no en el código.
- **El modelo se entrena una vez**: AutolandLLM (Llama 3.2 3B + QLoRA) aprende tareas del sector (intención, extracción,
  mensajes), no datos de una empresa.
- **El costo se reparte**: la infraestructura y la operación se prorratean entre tenants (se costea en la iteración 2).

## 3. Actores y responsabilidades (por tenant)

| Actor | Qué hace | Interviene en |
|---|---|---|
| Cliente | Consulta, reserva, pide crédito, responde propuestas, envía documentos | Portal / chat, correo |
| Asesor comercial | Atiende a mano lo que el agente no resuelve, resuelve disponibilidad y alternativas, hace seguimiento | HITL de reserva y crédito |
| Jefe de ventas | Autoriza o rechaza descuentos sobre el umbral; ve el tablero | HITL de descuento, reportes |
| Analista de créditos | Corrige datos, valida decisiones críticas o de baja confianza, sigue a las entidades | HITL de crédito |
| Equipo técnico | Recibe alertas de fallas (envíos, salud del chat) | Alertas |
| Entidad financiera | Evalúa el expediente y responde | API / portal |
| Administrador del tenant | Configura sedes, catálogo, políticas y usuarios | Backoffice (iteración 2) |

## 4. Procesos de negocio en alcance

| Proceso | BPMN TO-BE | Agente | Especificación |
|---|---|---|---|
| Atender la consulta de reserva | `docs/Atender_Consulta_Reserva_TO-BE_Agentico.bpmn` | AG-01 · Orquestador de reservas | `iteracion-1/spec.md` §2 |
| Gestionar el expediente de crédito vehicular | `docs/Gestionar_Expediente_Credito_TO-BE_Agentico.bpmn` | AG-02 · Orquestador de expedientes | `iteracion-1/spec.md` §3 |
| Atención conversacional (entrada única) | — (transversal) | Supervisor + asistente + red de seguridad | `iteracion-1/spec.md` §1 y §4 |
| Análisis de gestión (personal) | — (transversal) | Analista virtual (Deep Agent) | `iteracion-1/spec.md` §5 |

## 5. Volumen de referencia (supuestos, por concesionaria mediana)

| Variable | Valor supuesto | Uso |
|---|---|---|
| Consultas de reserva por mes | 600 | Dimensionar invocaciones del modelo y costo |
| Solicitudes de crédito por mes | 120 | Ídem |
| Turnos de conversación por consulta | 4 | Ídem |
| Tiempo de un asesor por consulta sin automatizar | 25 min | Beneficio (horas liberadas) |
| Tiempo de un analista por expediente sin automatizar | 90 min | Beneficio |

Estos supuestos se reemplazan por mediciones (trazas reales del sistema) en la iteración 2.
