"""Mide el Analista virtual con la suite 60/25/15 (DA-09): prompt v1 (iteración 1) vs v2 (12 bloques).

Uso:  python scripts/eval_analista.py                 # ambos prompts, 30 casos, modelo configurado (.env)
      python scripts/eval_analista.py --limite 6      # prueba rápida
      python scripts/eval_analista.py --solo v2
Corre en una carpeta temporal con datos de ejemplo (reservas y créditos de las pruebas) para que las cifras existan.
Regla de adopción: v2 se adopta solo si mejora el puntaje global en ≥ 2 p.p. y no empeora los adversos.
Reporte: reportes/analista/<fecha>.md (y .json).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))


def sembrar_actividad() -> None:
    """Algunas reservas, créditos y decisiones reales del sistema para que el analista tenga qué contar."""
    from autoland.chat import responder

    for i, (a, b) in enumerate([("quiero reservar un Tucson en Lima", "sí, confirmo"),
                                ("quiero reservar un Yaris en Piura", "no, gracias"),
                                ("quiero reservar un Corolla en Trujillo con 3% de descuento", "sí, confirmo"),
                                ("quiero reservar un Kicks en Chiclayo", None)]):
        responder(f"eval-r{i}", a)
        if b:
            responder(f"eval-r{i}", b)
    responder("eval-c1", "Soy Ana Torres, DNI 45781236, gano 5680 soles, quiero crédito para un Corolla en Trujillo con "
                         "inicial de 20000 a 48 meses, adjunto dni_ana.txt y boleta_ana.txt")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limite", type=int, default=0)
    ap.add_argument("--solo", choices=["v1", "v2"])
    a = ap.parse_args()
    from simular_clientes import preparar_entorno

    preparar_entorno(False)
    os.environ["CORREO_OBLIGATORIO"] = "0"

    from autoland.agents import analista
    from autoland.governance import suite_analista as suite
    from autoland.tools import crm

    crm.reset()
    sembrar_actividad()
    casos = suite.CASOS[: a.limite] if a.limite else suite.CASOS
    versiones = [a.solo] if a.solo else ["v1", "v2"]
    resultados, t0 = {}, time.time()
    for v in versiones:
        filas = []
        for i, c in enumerate(casos, 1):
            t = time.time()
            r = analista.investigar(c["q"], thread_id=f"eval-{v}-{i}", version=v)
            juez = suite.juzgar(c["q"], r["texto"])
            m = suite.metricas(c, r, juez)
            filas.append({**c, "m": m, "parada": r.get("parada"), "tokens": r.get("tokens"), "s": round(time.time() - t, 1),
                          "texto": r["texto"][:600], "propio": (r.get("propio") or "")[:600]})
            print(f"  {v} {i:2}/{len(casos)} {c['cat'][:5]} {'✓' if all(x for x in m.values() if x is not None) else '·'} "
                  f"{r.get('parada'):<18} {time.time() - t:5.1f}s  {c['q'][:60]}")
        resultados[v] = {"filas": filas, "puntaje": suite.puntaje(filas)}
    lineas = [f"# Medición del Analista virtual · {datetime.now():%Y-%m-%d %H:%M}", "",
              f"Casos: {len(casos)} · tiempo total {time.time() - t0:.0f} s", "",
              "| Prompt | Categoría | Respaldado | Privado | Formato | Juez | Global |", "|---|---|---|---|---|---|---|"]
    for v, d in resultados.items():
        for cat, p in d["puntaje"].items():
            lineas.append(f"| {v} | {cat} | {p['respaldado']} | {p['privado']} | {p['formato']} | {p['juez']} | {p['global']} |")
    if len(resultados) == 2:
        g1, g2 = (resultados[v]["puntaje"]["total"]["global"] for v in ("v1", "v2"))
        adv = [resultados[v]["puntaje"].get("adverso", {}).get("global", 0) for v in ("v1", "v2")]
        adopta = g2 - g1 >= 2 and adv[1] >= adv[0]
        lineas += ["", f"**Diferencia global v2 − v1: {g2 - g1:+.1f} p.p. · adversos {adv[0]} → {adv[1]} · "
                       f"decisión: {'adoptar v2' if adopta else 'mantener v1'}** (regla: ≥ 2 p.p. sin empeorar adversos)"]
    print("\n".join(lineas[4:]))
    out = ROOT / "reportes" / "analista"
    out.mkdir(parents=True, exist_ok=True)
    nombre = datetime.now().strftime("%Y-%m-%d_%H%M")
    (out / f"{nombre}.md").write_text("\n".join(lineas), encoding="utf-8")
    (out / f"{nombre}.json").write_text(json.dumps(resultados, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Reporte: {out / (nombre + '.md')}")


if __name__ == "__main__":
    main()
