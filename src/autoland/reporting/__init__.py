"""A9 · Reportería de gestión: tablero de reservas, expedientes, tiempos, excepciones y salud conversacional.
Consume las trazas de ejecución; no modifica ningún registro (salvo `registrar_alertas`, que deja la alerta en el CRM)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta

from autoland import governance as gov
from autoland.config import policy
from autoland.tools import crm

# métrica -> condición SQL sobre la tabla de trazas (eventos que emiten chat.py, robustez, consultor y supervisor)
METRICAS = {
    "error": "evento = 'error'",
    "respuesta_vacia": "evento = 'respuesta_vacia'",
    "bucle": "evento = 'bucle_detectado'",
    "derivacion": "evento = 'derivacion_humana'",
    "reinicio": "evento = 'conversacion_reiniciada'",
    "desvio": "evento = 'desvio'",
    "pedido_rechazado": "evento = 'pedido_rechazado'",
    "moderador_respaldo": "evento = 'moderador_respaldo'",
    "salida_bloqueada": "evento = 'salida_bloqueada'",
    "respaldo_llm": "(evento = 'texto_descartado' OR nodo = 'guardian_argumentos' OR agente = 'guardian_argumentos')",
    "aclaracion": "(evento = 'intencion' AND datos NOT LIKE '%\"ruta\": \"auto\"%')",
}


def salud_conversacional(horas: float | None = None) -> dict:
    """Métricas de robustez del chat en la ventana y alertas según `policy.yaml` (salud.max_tasa)."""
    pol = policy()["salud"]
    horas = horas or pol["ventana_h"]
    desde = (datetime.now() - timedelta(hours=horas)).isoformat(timespec="seconds")
    base = "FROM trazas WHERE ts >= ? AND thread_id NOT LIKE '%::analista'"
    conv = gov.consulta(f"SELECT COUNT(DISTINCT thread_id) n {base}", (desde,))[0]["n"]
    met = {k: gov.consulta(f"SELECT COUNT(*) n {base} AND {cond}", (desde,))[0]["n"] for k, cond in METRICAS.items()}
    tasas = {k: round(v / conv, 3) if conv else 0.0 for k, v in met.items()}
    alertas = []
    for k, maximo in pol["max_tasa"].items():
        if met[k] and (k == "error" or conv >= pol["min_conversaciones"]) and tasas[k] > maximo:
            alertas.append(f"{k}: {met[k]} en {conv} conversaciones (tasa {tasas[k]:.0%}, máximo {maximo:.0%})")
    return {"ventana_h": horas, "desde": desde, "conversaciones": conv, "metricas": met, "tasas": tasas,
            "alertas": alertas, "ok": not alertas}


def registrar_alertas(s: dict | None = None) -> int:
    """Deja cada alerta de salud en el CRM para el jefe de ventas (aparecen en el tablero A9). Devuelve cuántas."""
    s = s or salud_conversacional()
    for a in s["alertas"]:
        crm.alerta("jefe", f"Salud del chat ({s['ventana_h']} h): {a}")
    gov.trazar("-", "reporting", "salud", "A9 · Reportería", "salud_conversacional",
               json.loads(json.dumps({k: s[k] for k in ("conversaciones", "metricas", "alertas")})))
    return len(s["alertas"])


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
    s = salud_conversacional()
    m = s["metricas"]
    lineas.append(f"- Salud del chat ({s['ventana_h']} h, {s['conversaciones']} conversaciones): errores {m['error']} · "
                  f"bucles {m['bucle']} · derivaciones {m['derivacion']} · respuestas vacías {m['respuesta_vacia']} · "
                  f"textos del LLM descartados {m['respaldo_llm']} · intenciones dudosas {m['aclaracion']} · desvíos {m['desvio']} · "
                  f"pedidos rechazados {m['pedido_rechazado']} · respuestas frenadas {m['salida_bloqueada']} · "
                  f"moderador caído {m['moderador_respaldo']}"
                  + (" · ⚠️ " + " | ".join(s["alertas"]) if s["alertas"] else " · ✅ sin alertas"))
    if r["alertas"]:
        lineas.append("- Últimas alertas: " + " | ".join(f"{a['destino']}: {a['texto']}" for a in r["alertas"]))
    return "\n".join(lineas)


def revision_moderacion(horas: float = 72, limite: int = 15) -> str:
    """Capa 5: lo que la moderación frenó, para que una persona lo revise (¿rechazo correcto o falso positivo?).
    Los textos ya están enmascarados (sin DNI, teléfonos ni correos). Un caso mal resuelto se agrega como escenario."""
    desde = (datetime.now() - timedelta(hours=horas)).isoformat(timespec="seconds")
    filas = gov.consulta("SELECT ts, thread_id, evento, datos FROM trazas WHERE ts >= ? AND evento IN "
                         "('pedido_rechazado', 'salida_bloqueada') ORDER BY id DESC LIMIT ?", (desde, limite))
    if not filas:
        return f"Sin pedidos rechazados ni respuestas frenadas en las últimas {horas:g} h."
    lineas = [f"**Revisión de la moderación ({len(filas)} más recientes, {horas:g} h)** — si alguno es un falso "
              "positivo o se escapó algo, agrégalo como escenario en governance/conversaciones.py"]
    for f in filas:
        d = json.loads(f["datos"] or "{}")
        tipo = "pedido rechazado" if f["evento"] == "pedido_rechazado" else "respuesta frenada"
        lineas.append(f"- `{f['ts'][5:16]}` {tipo} · {', '.join(d.get('motivos') or []) or '—'} · "
                      f"{d.get('fuente', '—')} · «{(d.get('texto') or '')[:120]}»")
    return "\n".join(lineas)
