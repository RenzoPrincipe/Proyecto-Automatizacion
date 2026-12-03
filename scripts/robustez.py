"""Batería de conversaciones de robustez contra el sistema REAL (modelo configurado en .env), con tiempos por turno.

pytest corre la misma batería con el modelo simulado (rápido); este script verifica que con el LLM real se cumplan las
mismas expectativas e invariantes, y mide cuánto tarda cada turno. Corre en una carpeta temporal (no toca el CRM).

Uso:  python scripts/robustez.py [--filtro reserva] [--max-turno 60]
Reporte: reportes/robustez/<fecha>.md (y .json). Sale con 1 si algún escenario falla.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from simular_clientes import preparar_entorno  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--filtro", default="", help="solo escenarios cuyo nombre o categoría contenga este texto")
    ap.add_argument("--max-turno", type=float, default=60.0, help="segundos máximos aceptables por turno")
    ap.add_argument("--mock", action="store_true")
    a = ap.parse_args()
    preparar_entorno(a.mock)

    from autoland.chat import responder
    from autoland.governance import conversaciones as conv
    from autoland.tools import crm

    crm.reset()
    hechos = conv.fuente_de_hechos()
    escenarios = [e for e in conv.todos() if a.filtro in e["nombre"] or a.filtro in e.get("cat", "")]
    resultados, t0 = [], time.time()
    for i, esc in enumerate(escenarios, 1):
        crm.reset()  # cada escenario parte del inventario semilla (como en pytest): no depende de los anteriores
        r = conv.ejecutar(esc, responder, f"rob-real-{i}", hechos)
        lentos = [(k + 1, s) for k, s in enumerate(r["tiempos"]) if s > a.max_turno]
        r["fallas"] += [(k, "(tiempo)", f"[tiempo] el turno tardó {s:.0f} s (máximo {a.max_turno:.0f} s)") for k, s in lentos]
        r["ok"] = not r["fallas"]
        resultados.append(r)
        print(f"  {'✅' if r['ok'] else '❌'} {i:2d}/{len(escenarios)} {esc['nombre']:40s} {sum(r['tiempos']):6.1f} s", flush=True)

    tiempos = [s for r in resultados for s, tr in zip(r["tiempos"], r["turnos"]) if not tr["texto"].startswith("/")]
    backend = "mock" if a.mock else os.environ.get("LLM_BACKEND", "?")
    extra = (f"Backend LLM: {backend} · {len(resultados)} escenarios · {len(tiempos)} turnos · "
             f"tiempo por turno: mediana {statistics.median(tiempos):.1f} s, p90 "
             f"{sorted(tiempos)[int(len(tiempos) * 0.9) - 1]:.1f} s, máx. {max(tiempos):.1f} s · "
             f"total {time.time() - t0:.0f} s")
    out = ROOT / "reportes" / "robustez"
    out.mkdir(parents=True, exist_ok=True)
    nombre = datetime.now().strftime("%Y-%m-%d_%H%M")
    (out / f"{nombre}.md").write_text(conv.reporte_md(resultados, "Robustez del chat (modelo real)", extra), encoding="utf-8")
    (out / f"{nombre}.json").write_text(json.dumps(resultados, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    ok = sum(r["ok"] for r in resultados)
    print(f"\n{ok}/{len(resultados)} escenarios sin fallas · {extra}\nReporte: {out / nombre}.md")
    sys.exit(0 if ok == len(resultados) else 1)


if __name__ == "__main__":
    main()
