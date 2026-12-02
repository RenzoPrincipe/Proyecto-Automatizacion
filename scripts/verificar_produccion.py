"""¿Está Autoland listo para producción? Revisa LLM, decisión, RAG, checkpointer y CRM con la configuración de .env.

Uso:  python scripts/verificar_produccion.py [--rapido]   (--rapido no carga el modelo)
Sale con código 1 si algún componente usa un respaldo o falla (útil antes de desplegar o en CI).
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from autoland import produccion  # noqa: E402

ICONO = {"ok": "OK ", "degradado": "!! ", "error": "XX "}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rapido", action="store_true", help="no carga el modelo (solo revisa archivos y servicios)")
    logging.basicConfig(level=logging.ERROR)
    r = produccion.verificar(cargar=not ap.parse_args().rapido)
    print(f"Entorno configurado: {r['entorno']}\n")
    for nombre, c in r["componentes"].items():
        print(f"  {ICONO[c['estado']]} {nombre:<13} {c['estado']:<10} {c['detalle']}")
    print("\n" + ("LISTO para producción." if r["listo"] else "NO está listo para producción."))
    sys.exit(0 if r["listo"] else 1)


if __name__ == "__main__":
    main()
