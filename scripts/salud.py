"""Salud conversacional del chat a partir de las trazas: errores, bucles, derivaciones, respuestas vacías, textos del
LLM descartados por el guardián e intenciones dudosas, con alertas según configs/policy.yaml (salud.max_tasa).

Uso:  python scripts/salud.py [--horas 24] [--registrar]
      --registrar: deja cada alerta en el CRM para el jefe de ventas (se ve en /reporte). Sale con 1 si hay alertas.
En AWS se programa cada hora (EventBridge) igual que los temporizadores; ver infra/aws/README.md.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from autoland.reporting import registrar_alertas, salud_conversacional  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--horas", type=float, default=None)
    ap.add_argument("--registrar", action="store_true")
    a = ap.parse_args()
    s = salud_conversacional(a.horas)
    print(f"Salud del chat · últimas {s['ventana_h']} h · {s['conversaciones']} conversaciones\n")
    for k, n in s["metricas"].items():
        print(f"  {k:16s} {n:5d}   ({s['tasas'][k]:.1%} por conversación)")
    print("\n" + ("⚠️  ALERTAS:\n  - " + "\n  - ".join(s["alertas"]) if s["alertas"] else "✅ Sin alertas."))
    if a.registrar and s["alertas"]:
        print(f"\n{registrar_alertas(s)} alertas registradas para el jefe de ventas.")
    sys.exit(1 if s["alertas"] else 0)


if __name__ == "__main__":
    main()
