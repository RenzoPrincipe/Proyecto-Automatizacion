"""A9 · Reportería de gestión: tablero de reservas, expedientes, tiempos y excepciones.
Consume las trazas de ejecución; no modifica ningún registro."""
from __future__ import annotations

from autoland import governance as gov
from autoland.tools import crm


def tablero() -> str:
    r = crm.resumen()
    fila = lambda xs: " · ".join(f"{x['estado']}: {x['n']}" for x in xs) or "—"  # noqa: E731
    dec = gov.consulta("SELECT tipo, ruta, COUNT(*) n, ROUND(AVG(p),2) p FROM decisiones GROUP BY tipo, ruta ORDER BY tipo")
    fb = gov.consulta("SELECT tipo, COUNT(*) n, ROUND(AVG(acierto),2) acierto FROM feedback GROUP BY tipo")
    hitl = gov.consulta("SELECT COUNT(*) n FROM trazas WHERE nodo LIKE '%hitl%'")[0]["n"]
    lineas = [
        "**Tablero A9 · Autoland**",
        f"- Consultas de reserva: {fila(r['consultas'])}",
        f"- Expedientes de crédito: {fila(r['expedientes'])}",
        f"- Inventario: {fila(r['inventario'])}",
        f"- Intervenciones humanas (HITL): {hitl}",
        "- Decisiones por ruta: " + (" · ".join(f"{d['tipo']}/{d['ruta']}: {d['n']} (p̄ {d['p']})" for d in dec) or "—"),
        "- Feedback humano (acierto del modelo): " + (" · ".join(f"{f['tipo']}: {f['acierto']} en {f['n']}" for f in fb) or "—"),
    ]
    if r["alertas"]:
        lineas.append("- Últimas alertas: " + " | ".join(f"{a['destino']}: {a['texto']}" for a in r["alertas"]))
    return "\n".join(lineas)
