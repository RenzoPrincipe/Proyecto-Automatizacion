# Autoland · Desarrollo guiado por especificaciones (SDD)

El proyecto sigue el marco **SDD** (*Spec-Driven Development*): primero se acuerda **qué** debe hacer el sistema y bajo
qué principios, y solo después **cómo**. Cada artefacto lo propone el equipo (o un agente de código) y lo **revisa y
aprueba una persona** antes de pasar al siguiente.

```
constitution.md  →  spec.md  →  plan.md  →  tasks.md  →  código + pruebas  →  validacion.md
 (principios)      (qué)        (cómo)      (pasos)                            (evidencia)
      ↑ revisión humana en cada flecha (estado registrado en la tabla de abajo)
```

| Artefacto | Qué contiene | Quién lo aprueba |
|---|---|---|
| [`constitution.md`](constitution.md) | Principios no negociables que ninguna especificación ni línea de código puede violar | Equipo completo |
| [`organizacion.md`](organizacion.md) | Sector, organización escalada (plataforma para varias concesionarias), actores y procesos | Equipo |
| `iteracion-N/spec.md` | Especificación de los procesos (desde los BPMN TO-BE) con criterios de aceptación verificables | Responsable de negocio del equipo |
| `iteracion-N/plan.md` | Plan técnico: arquitectura, agentes, datos y decisiones | Responsable técnico |
| `iteracion-N/tasks.md` | Tareas pequeñas, cada una con su prueba | Responsable técnico |
| `iteracion-N/validacion.md` | Trazabilidad criterio → prueba y resultados medidos | Equipo |

Los agentes de código (Claude Code, Codex) trabajan con estas reglas: ver [`AGENTS.md`](../../AGENTS.md).

## Iteraciones

| Iteración | Alcance | Estado |
|---|---|---|
| [1](iteracion-1/) | Organización escalada, constitución, especificación de los procesos de reserva y crédito, plan, tareas y validación del sistema construido (AG-01, AG-02, supervisor, Deep Agent, robustez) **+ servicios reales** (entidades, correo, documentos, plazos) por el art. 7.2 | Aprobada el 2026-12-02 — en implementación de los servicios reales (INT-01…06) |
| [2](iteracion-2/) | Deep Agents (4 pilares, frenos, prompt de 12 bloques medido), 3 concesionarias aisladas (tenant), sesiones del personal, backoffice y portal del cliente, despliegue documentado (componentes y AWS), costos (TCO, ROI, VAN), constitución v2 y conclusiones | Spec, plan y tareas aprobados el 2026-12-02 — en implementación |

## Registro de aprobaciones

| Artefacto | Versión | Revisado por | Fecha | Resultado / observaciones |
|---|---|---|---|---|
| constitution.md | v1.2 | Arhuis Chigne, Walter · Rodríguez Bocanegra, Cristian · Príncipe Guadiamos, Renzo · Vásquez Aliaga, Julio | 2026-12-02 | **Aprobada con un cambio**: el art. 7.2 (sin simulaciones) rige desde la iteración 1, no desde la 2 |
| organizacion.md | v1 | Arhuis Chigne, Walter · Rodríguez Bocanegra, Cristian · Príncipe Guadiamos, Renzo · Vásquez Aliaga, Julio | 2026-12-02 | Aprobada (incluye las concesionarias Motor Andino y Rueda Segura Seminuevos) |
| iteracion-1/spec.md | v1 | Arhuis Chigne, Walter · Rodríguez Bocanegra, Cristian · Príncipe Guadiamos, Renzo · Vásquez Aliaga, Julio | 2026-12-02 | Aprobada. Ampliación v1.1 (INT-01…06, art. 7.2) **aprobada el mismo día** |
| iteracion-1/plan.md | v1 | Arhuis Chigne, Walter · Rodríguez Bocanegra, Cristian · Príncipe Guadiamos, Renzo · Vásquez Aliaga, Julio | 2026-12-02 | Aprobado (D1–D16, incluida la ampliación) |
| iteracion-1/tasks.md | v1 | Arhuis Chigne, Walter · Rodríguez Bocanegra, Cristian · Príncipe Guadiamos, Renzo · Vásquez Aliaga, Julio | 2026-12-02 | Aprobado (T1-01…24, incluida la ampliación) |
| iteracion-1/validacion.md | v1 | Arhuis Chigne, Walter · Rodríguez Bocanegra, Cristian · Príncipe Guadiamos, Renzo · Vásquez Aliaga, Julio | 2026-12-02 | Aprobada: 48/48 criterios con prueba, 212 pruebas, batería 75/75 |
| iteracion-2/spec.md | v1 | Arhuis Chigne, Walter · Rodríguez Bocanegra, Cristian · Príncipe Guadiamos, Renzo · Vásquez Aliaga, Julio | 2026-12-02 | Aprobado. Decisiones: el Analista usa el modelo local; el cliente entra sin inicio de sesión por la dirección de su concesionaria |
| iteracion-2/plan.md | v1 | Arhuis Chigne, Walter · Rodríguez Bocanegra, Cristian · Príncipe Guadiamos, Renzo · Vásquez Aliaga, Julio | 2026-12-02 | Aprobado. Decisiones: el Analista usa el modelo local; el cliente entra sin inicio de sesión por la dirección de su concesionaria |
| iteracion-2/tasks.md | v1 | Arhuis Chigne, Walter · Rodríguez Bocanegra, Cristian · Príncipe Guadiamos, Renzo · Vásquez Aliaga, Julio | 2026-12-02 | Aprobado. Decisiones: el Analista usa el modelo local; el cliente entra sin inicio de sesión por la dirección de su concesionaria |
| constitution.md | v2 | Arhuis Chigne, Walter · Rodríguez Bocanegra, Cristian · Príncipe Guadiamos, Renzo · Vásquez Aliaga, Julio | 2026-12-03 | Aprobada: aislamiento verificable, identidad en las decisiones, Deep Agents con frenos, medición de prompts y operación |
| iteracion-2/plan.md · D2-1 | v1.1 | Arhuis Chigne, Walter · Rodríguez Bocanegra, Cristian · Príncipe Guadiamos, Renzo · Vásquez Aliaga, Julio | 2026-12-03 | Confirmado: una base por concesionaria (en AWS, esquema por tenant con RLS) |
| iteracion-2/conclusiones.md | borrador | _(en ajuste por el equipo)_ | | |
