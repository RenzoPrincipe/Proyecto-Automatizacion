"""BUCLE DE CALIBRACIÓN: cada decisión humana (HITL) es una etiqueta.

Lee data/runtime/trazas.sqlite (tabla feedback), calcula Brier y ECE por tipo de decisión,
sugiere los umbrales tau_auto y avisa la deriva (ECE > 0.10 o caída de acierto).
Con --aplicar escribe los tau sugeridos en configs/policy.yaml.

Uso:  python scripts/calibrate.py [--aplicar]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from autoland import governance as gov  # noqa: E402
from autoland.governance.calibracion import brier, ece, sugerir_tau  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--aplicar", action="store_true")
    ap.add_argument("--objetivo", type=float, default=0.95)
    a = ap.parse_args()
    filas = gov.consulta("SELECT tipo, p, acierto, ts FROM feedback ORDER BY id")
    if not filas:
        print("Sin feedback humano todavía. Usa el chat y resuelve algunas compuertas HITL.")
        return
    politica = yaml.safe_load(open(ROOT / "configs" / "policy.yaml", encoding="utf-8"))
    for tipo in sorted({f["tipo"] for f in filas}):
        sub = [f for f in filas if f["tipo"] == tipo]
        conf, ok = [f["p"] for f in sub], [f["acierto"] for f in sub]
        e = ece(conf, ok)
        mitad = len(ok) // 2
        deriva = e > 0.10 or (mitad >= 10 and sum(ok[mitad:]) / len(ok[mitad:]) < sum(ok[:mitad]) / mitad - 0.10)
        tau = sugerir_tau(conf, ok, a.objetivo)
        print(f"{tipo:20s} n={len(sub):4d} acierto={sum(ok) / len(ok):.2f} Brier={brier(conf, ok):.3f} "
              f"ECE={e:.3f} tau_sugerido={tau} {'⚠ ALARMA DE DERIVA' if deriva else ''}")
        if a.aplicar and tau is not None and tipo in politica["umbrales"]:
            politica["umbrales"][tipo]["tau_auto"] = tau
    if a.aplicar:
        yaml.safe_dump(politica, open(ROOT / "configs" / "policy.yaml", "w", encoding="utf-8"), allow_unicode=True, sort_keys=False)
        print("Umbrales actualizados en configs/policy.yaml")


if __name__ == "__main__":
    main()
