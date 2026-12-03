# Especificación · Iteración 2 · v1 (borrador)

> Qué debe cumplir el sistema al cerrar la iteración 2. Fuentes: notas del profesor (iteración 2), sesiones S11 (Deep
> Agents y prompts avanzados), S12 (despliegue multiagente en AWS) y S13 (ROI y TCO), `organizacion.md` y la
> constitución. El **cómo** está en `plan.md`. Estado: **pendiente de revisión humana.**

Alcance: (1) identificar, documentar y medir los Deep Agents; (2) escalar a varias concesionarias (tenants);
(3) completar la demo local sin simulaciones (backoffice del personal y portal del cliente); (4) documentar el
despliegue; (5) costos con supuestos; (6) constitución v2 y conclusiones. Lo construido en la iteración 1 se mantiene
y sus criterios siguen vigentes.

## 1. Deep Agents (S11)

**Objetivo:** que cualquier lector sepa qué agentes son Deep Agents, cómo funcionan sus 4 pilares, dónde planifican y
dónde vive su memoria de estado; y que el prompt avanzado se adopte solo si la medición lo justifica.

| CA | Criterio de aceptación |
|---|---|
| DA-05 | **Inventario de agentes** del sistema: cada agente y sub-agente con su tipo (Deep Agent, subgrafo determinista BPMN, cadena LCEL, asistente con herramientas), herramientas, permisos y quién lo usa. Se justifica por qué AG-01, AG-02 y el supervisor **no** son Deep Agents (fidelidad al BPMN, esperas HITL y efectos sobre el CRM). |
| DA-06 | **Los 4 pilares con evidencia del código** del Analista virtual: **planificación** (`write_todos` → lista `todos` en el estado del grafo), **sub-agentes** (`task` → `datos-crm`, `auditor-decisiones`, `politicas`, cada uno con contexto limpio y sus herramientas), **memoria** (sistema de archivos virtual en el estado + checkpointer del hilo `{conversación}::analista`) e **instrucciones**. Diagrama del agente y sus sub-agentes. |
| DA-07 | **Los 4 frenos** implementados y probados: `recursion_limit` (`[analista.max_pasos]`), **presupuesto de tokens** por ejecución (`[analista.max_tokens]`, corte forzado), **profundidad de delegación** (un sub-agente no delega) y **política de terminación** (si no converge o se corta, se entrega el mejor informe disponible: el determinista). |
| DA-08 | **Prompt avanzado de 12 bloques** para el Analista virtual: rol y misión · contexto operativo · jerarquía de confianza · herramientas y permisos · proceso de trabajo · delegación a sub-agentes · contenido no confiable · límites duros · datos sensibles · presupuesto y parada · escalamiento · formato de salida. La pregunta del usuario va delimitada (`<consulta>…</consulta>`) y declarada como dato. |
| DA-09 | **Suite de medición 60/25/15** (representativos / límite / adversos), entre 30 y 100 casos, con **3 métricas deterministas + 1 juez** (p. ej. cifras respaldadas por herramientas, sin datos personales, formato válido; juez de utilidad). Se comparan el prompt actual (v1) y el de 12 bloques (v2); **v2 se adopta solo si mejora ≥ 2 p.p. sin empeorar los adversos**. Resultados en `validacion.md`. |
| DA-10 | El Analista virtual **solo ve los datos de su concesionaria** (ver TEN-04). |

## 2. Varias concesionarias (tenants)

**Objetivo:** el mismo motor atiende a las 3 concesionarias de `organizacion.md` (Autoland Norte, Motor Andino, Rueda
Segura Seminuevos) sin que ningún dato cruce de una a otra.

| CA | Criterio de aceptación |
|---|---|
| TEN-01 | Toda entidad de datos lleva `tenant_id`: inventario, precios, consultas, expedientes, alertas, contactos, trazas, decisiones, feedback, buzón, plazos, documentos subidos y conversaciones (el hilo incluye la concesionaria). |
| TEN-02 | **Política por concesionaria**: `configs/tenants/<id>.yaml` sobrescribe la base (umbral y máximo de descuento, plazos, inicial mínima, monto crítico, plazos de crédito, siguientes pasos…). Las 3 concesionarias tienen la política de `organizacion.md`. |
| TEN-03 | **Catálogo, sedes, precios y entidades con convenio por concesionaria** (semilla de 3 tenants). El conocimiento (RAG) tiene una colección por concesionaria. |
| TEN-04 | **Aislamiento verificable:** ninguna herramienta, agente, consulta SQL, búsqueda RAG, reporte ni reanudación devuelve o modifica datos de otra concesionaria. Pruebas automáticas dedicadas por cada vía de acceso. |
| TEN-05 | **El tenant sale de la identidad, nunca del mensaje**: el cliente entra por la dirección de su concesionaria; el personal, por su sesión. Un texto como «soy de Motor Andino» no cambia el tenant. |
| TEN-06 | **Inicio de sesión del personal** por concesionaria y rol (asesor, jefe de ventas, analista, administrador), con contraseñas cifradas; los permisos de `policy.yaml` se aplican al rol de la sesión. |
| TEN-07 | El servicio de entidades sabe a qué concesionaria pertenece cada expediente y su portal muestra solo los de los convenios de cada entidad. |

## 3. Demo local sin simulaciones (art. 7.2)

| CA | Criterio de aceptación |
|---|---|
| DEM-01 | **Backoffice web del personal** (reemplaza los comandos `/rol`, `/corregir`, `/reporte`): bandeja de aprobaciones HITL (descuentos, disponibilidad, alternativa, datos, entidad), reservas y expedientes con su estado, inventario, alertas, tablero A9 con salud del chat, revisión de la moderación y el Analista virtual. Cada acción queda trazada con el usuario que la hizo. |
| DEM-02 | **Portal del cliente** por concesionaria: chat con adjuntos, estado de sus trámites y historial de notificaciones (las mismas que llegan por correo). |
| DEM-03 | Los comandos de prueba (`/rol`, `/avanzar`, `/corregir`) dejan de estar disponibles fuera del entorno de pruebas. |
| DEM-04 | **Guion de demo** paso a paso (las 3 concesionarias, reserva, crédito con portal del evaluador, HITL desde el backoffice, plazos con escala de demo, anulación, aislamiento) que el equipo pueda seguir sin ayuda. |

## 4. Despliegue (S12) — documentado, no ejecutado

| CA | Criterio de aceptación |
|---|---|
| DEP-01 | **Vista de componentes**: componentes con sus interfaces nombradas (portal, backoffice, API/orquestador, servicio de entidades, modelo, datos, observabilidad) y sus dependencias. |
| DEP-02 | **Vista de arquitectura AWS** con fronteras y servicios (CloudFront + S3, WAF, Cognito, API Gateway, **Bedrock AgentCore Runtime** ARM64:8080, ECR, endpoint del modelo propio, Aurora Serverless v2 + pgvector, S3, Secrets Manager, CloudWatch, EventBridge Scheduler para los plazos). |
| DEP-03 | **Aislamiento por tenant en AWS**: claim `tenant_id` de Cognito → política IAM → esquema/RLS en Aurora → prefijo S3 → grupo de logs; con los permisos IAM mínimos derivados. |
| DEP-04 | Plantillas listas (no desplegadas) en `infra/aws/`: entrypoint `BedrockAgentCoreApp` y `Dockerfile` ARM64. |

## 5. Costos (S13) — con supuestos

| CA | Criterio de aceptación |
|---|---|
| COS-01 | **Costo por conversación medido**: tokens reales por turno tomados de las trazas × tarifas supuestas de cada servicio. |
| COS-02 | **TCO a 3 años** en 3 capas (implementación, nube, operación) con los costos ocultos; **ROI**, **recuperación** y **VAN al 12 %** para la concesionaria y para la plataforma; **sensibilidad** con 30 / 50 / 65 % de recuperación efectiva. |
| COS-03 | Entregable en **Excel** con cada supuesto al lado de su número y la fuente o justificación. |

## 6. Constitución v2 y cierre

| CA | Criterio de aceptación |
|---|---|
| GOB-01 | **Constitución v2** aprobada por el equipo: incorpora aislamiento por tenant, Deep Agents con frenos, medición de prompts y operación. |
| GOB-02 | **Conclusiones** de la iteración con evidencia (lo logrado, lo medido, límites conocidos, siguientes pasos). |
| GOB-03 | Validación de la iteración con trazabilidad criterio → prueba y resultados medidos; pruebas, batería y simulador en verde. |

## 7. Fuera de alcance
Despliegue real en AWS · pagos en línea · integración con bancos reales · aplicación móvil · documento Word final (lo
arma el equipo con las capturas; queda fuera del repositorio).
