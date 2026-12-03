# Constitución de Autoland · v2

> Estado: **v2 aprobada por el equipo el 2026-12-03** (multi-concesionaria, Deep Agents, medición y operación; v1.2 del 2026-12-02). Registro en `docs/sdd/README.md`.
> Estos principios están por encima de cualquier especificación, plan, prompt o línea de código. Si una tarea los
> contradice, la tarea se corrige, no el principio. Cambiar un principio exige una nueva versión aprobada por el equipo.

## Artículo 1 · Las personas deciden lo crítico
1. Toda decisión de riesgo (descuento sobre el umbral, entidad financiera ante duda o monto crítico, corrección de datos,
   atención manual) la toma o valida una **persona con el rol autorizado** (HITL).
2. Una **probabilidad nunca concede una autorización**: los umbrales (`tau_auto`, `tau_rev`) solo deciden si el sistema
   actúa, pide revisión o escala; los permisos están en `configs/policy.yaml`, nunca en un prompt.
3. El cliente siempre puede salir: «cancelar», «empezar de nuevo» o «hablar con un asesor» funcionan en cualquier momento.
4. Toda decisión humana se toma con una **identidad autenticada** y su rol; queda trazado quién decidió.

## Artículo 2 · El modelo propone, las reglas validan
1. Toda salida de un LLM pasa por validación determinista (catálogo, rangos, esquema, guardián de hechos) y tiene un
   respaldo que no depende del modelo. **El flujo nunca depende de una alucinación.**
2. Ninguna cifra, código, precio o disponibilidad se comunica si no proviene de una fuente de datos del sistema.
3. Los agentes libres (asistente, Deep Agent) solo tienen herramientas de **lectura**; los efectos (bloquear, confirmar,
   enviar) solo ocurren en nodos del proceso BPMN.
4. El texto del cliente es **dato, no instrucción**: nada de lo que escriba cambia reglas, permisos ni herramientas.

## Artículo 3 · Fidelidad al proceso
1. **Un nodo por tarea BPMN**; las esperas (cliente, personal, reloj) son puntos de interrupción explícitos y
   reanudables; los plazos del negocio (12 h, 24 h, 4 h, 3 d, 10 d) se cumplen con un reloj del sistema, no con `sleep`.
2. Ningún trámite queda atrapado: toda espera admite desvíos (otra pregunta, cancelación) y tiene un vencimiento.

## Artículo 4 · Privacidad y aislamiento
1. Datos personales (DNI, ingresos, documentos) tratados según la **Ley 29733**: se enmascaran en trazas y reportes, no
   salen del sistema y no se envían a servicios externos de observabilidad sin anonimizar.
2. **Ningún dato cruza concesionarias.** El tenant se determina por la identidad (dirección del portal del cliente o
   sesión del personal), nunca por un mensaje ni por el modelo. Toda vía de acceso a datos (herramientas, consultas,
   RAG, reportes, reanudaciones, agentes) filtra por tenant en una sola capa y tiene una prueba de aislamiento.
3. Secretos (claves, contraseñas, tokens) solo en variables de entorno o un gestor de secretos; nunca en el repositorio.

## Artículo 5 · Trazabilidad y evidencia
1. Toda decisión automática queda registrada con su probabilidad, ruta (auto / revisión / escalamiento) y evidencia.
2. Todo evento relevante del chat (desvíos, bucles, derivaciones, textos descartados) se traza y alimenta métricas de
   salud con alertas.

## Artículo 6 · Ninguna mejora sin medirla
1. Toda funcionalidad nueva llega con su **prueba automática**; ningún cambio se integra con pruebas en rojo.
2. Un cambio de prompt, modelo o regla se adopta solo si una **suite medible** (representativos, límite y adversos)
   demuestra que mejora sin regresiones; un caso que falla en la vida real se convierte en caso de prueba permanente.
3. **El mismo formato en entrenamiento e inferencia**: cambiar un prompt de una tarea entrenada obliga a regenerar datos
   y reentrenar.
4. Un prompt o técnica nueva se adopta solo si una suite 60/25/15 muestra una mejora de al menos 2 puntos sin empeorar
   los casos adversos; la comparación queda registrada en la validación.

## Artículo 7 · Listo para producción
1. En modo producción el sistema **no arranca** si algún componente funciona con un respaldo (modelo simulado, RAG por
   palabras clave, decisión por reglas); los respaldos por llamada siguen activos para fallas puntuales.
2. La demo representa el sistema como si ya estuviera implantado: los procesos usan datos, documentos, plazos y canales
   reales o servicios equivalentes, no simulaciones dentro del código.
   **Vigencia: desde la iteración 1** (decisión del equipo en la revisión del 2026-12-02): entidades financieras,
   mensajería, documentos y plazos funcionan como servicios reales, no simulados dentro del código. Las simulaciones de
   fallas (`*_FALLA`) y el reloj manual (`/avanzar`) quedan solo para las pruebas automáticas.

## Artículo 8 · Trabajo con SDD
1. Ningún cambio de comportamiento sin especificación: primero `spec.md`, luego `plan.md` y `tasks.md`, revisados por
   una persona; la validación se documenta con evidencia medida.
2. Los agentes de código siguen `AGENTS.md` y esta constitución.

## Artículo 9 · Deep Agents con frenos
1. Un Deep Agent solo se usa donde el trabajo es abierto (investigación, análisis); los procesos con efectos
   (reservar, enviar, aprobar) son grafos deterministas fieles al BPMN.
2. Su plan y su memoria viven en el estado del grafo, no en el texto; sus herramientas son de lectura.
3. Siempre con los 4 frenos: máximo de pasos, presupuesto de tokens, sin delegación en cadena y una política de
   terminación que entrega una respuesta verificable aunque el agente no converja.

## Artículo 10 · Operación responsable
1. El costo por conversación se mide con las trazas reales y se revisa al cambiar de modelo o de proveedor.
2. Toda alerta (salud del chat, moderación, servicios caídos) llega al personal de la concesionaria afectada.
3. La plataforma se puede desplegar en la nube sin cambiar las reglas: lo que en local es una base por concesionaria,
   en AWS es aislamiento por identidad (Cognito), permisos (IAM), datos (esquema y RLS) y registros (log groups).
