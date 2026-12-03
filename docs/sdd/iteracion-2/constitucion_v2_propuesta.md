# Propuesta de constitución v2 (cambios sobre la v1.2)

> Se aplica a `docs/sdd/constitution.md` solo cuando el equipo la apruebe (GOB-01). Los artículos que no se mencionan
> quedan igual.

## Cambios

**Art. 4 · Privacidad y aislamiento** — el punto 2 pasa de intención a regla verificable:
> 2. **Ningún dato cruza concesionarias.** El tenant se determina por la identidad (dirección del portal del cliente o
> sesión del personal), nunca por un mensaje ni por el modelo. Toda vía de acceso a datos (herramientas, consultas,
> RAG, reportes, reanudaciones, agentes) filtra por tenant en una sola capa y tiene una prueba de aislamiento.

**Art. 1 · Las personas deciden lo crítico** — se agrega:
> 4. Toda decisión humana se toma con una **identidad autenticada** y su rol; queda trazado quién decidió.

**Nuevo Art. 9 · Deep Agents con frenos**
> 1. Un Deep Agent solo se usa donde el trabajo es abierto (investigación, análisis); los procesos con efectos
> (reservar, enviar, aprobar) son grafos deterministas fieles al BPMN.
> 2. Su plan y su memoria viven en el estado del grafo, no en el texto; sus herramientas son de lectura.
> 3. Siempre con los 4 frenos: máximo de pasos, presupuesto de tokens, sin delegación en cadena y una política de
> terminación que entrega una respuesta verificable aunque el agente no converja.

**Art. 6 · Ninguna mejora sin medirla** — se agrega:
> 4. Un prompt o técnica nueva se adopta solo si una suite 60/25/15 muestra una mejora de al menos 2 puntos sin empeorar
> los casos adversos; la comparación queda registrada en la validación.

**Nuevo Art. 10 · Operación responsable**
> 1. El costo por conversación se mide con las trazas reales y se revisa al cambiar de modelo o de proveedor.
> 2. Toda alerta (salud del chat, moderación, servicios caídos) llega al personal de la concesionaria afectada.
> 3. La plataforma se puede desplegar en la nube sin cambiar las reglas: lo que en local es una columna `tenant_id`,
> en AWS es aislamiento por identidad (Cognito), permisos (IAM), datos (RLS) y registros (log groups) por tenant.
