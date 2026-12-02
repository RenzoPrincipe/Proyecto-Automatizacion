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
| [1](iteracion-1/) | Organización escalada, constitución v1, especificación de los procesos de reserva y crédito, plan, tareas y validación del sistema construido (AG-01, AG-02, supervisor, Deep Agent, robustez) | Documentada — pendiente de revisión humana |
| 2 | Deep Agents (4 pilares, prompt de 12 bloques medido), multi-concesionaria (tenant), constitución v2, despliegue (vistas de componentes y arquitectura AWS), costos (TCO, ROI, VAN) y demo local sin simulaciones | Planificada (`docs/plan_cambio_enfoque.md`) |

## Registro de aprobaciones

| Artefacto | Versión | Revisado por | Fecha | Resultado / observaciones |
|---|---|---|---|---|
| constitution.md | v1.1 | _(pendiente)_ | | |
| organizacion.md | v1 | _(pendiente)_ | | |
| iteracion-1/spec.md | v1 | _(pendiente)_ | | |
| iteracion-1/plan.md | v1 | _(pendiente)_ | | |
| iteracion-1/tasks.md | v1 | _(pendiente)_ | | |
| iteracion-1/validacion.md | v1 | _(pendiente)_ | | |
