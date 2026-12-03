"""Crea los usuarios del personal para la demo: asesor, jefe, analista y administrador de cada concesionaria (TEN-06).

Uso:  python scripts/usuarios_demo.py            -> crea los que falten
      python scripts/usuarios_demo.py --renovar  -> vuelve a generar todas las contraseñas
Las contraseñas son aleatorias y se guardan SOLO en data/runtime/usuarios_demo.txt (no se sube al repositorio ni se
muestra en pantalla). Para entregar la demo, cada integrante abre ese archivo en su PC.
"""
from __future__ import annotations

import argparse
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from autoland import identidad, tenant  # noqa: E402
from autoland.config import settings  # noqa: E402

NOMBRES = {"asesor": "Asesor comercial", "jefe": "Jefe de ventas", "analista": "Analista de créditos",
           "admin": "Administrador"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--renovar", action="store_true")
    a = ap.parse_args()
    existentes = {u["usuario"] for u in identidad.usuarios()}
    archivo = settings.runtime_dir / "usuarios_demo.txt"
    previas = archivo.read_text(encoding="utf-8").splitlines() if archivo.exists() and not a.renovar else []
    lineas = previas or ["# Usuarios de la demo (NO subir al repositorio). usuario · concesionaria · rol · contraseña"]
    creados = 0
    for t in tenant.ids():
        for rol, nombre in NOMBRES.items():
            usuario = f"{rol}@{t}"
            if usuario in existentes and not a.renovar:
                continue
            clave = secrets.token_urlsafe(9)
            identidad.crear_usuario(usuario, t, f"{nombre} · {tenant.nombre(t)}", rol, clave)
            lineas.append(f"{usuario} · {tenant.nombre(t)} · {rol} · {clave}")
            creados += 1
    archivo.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print(f"{creados} usuarios creados o renovados. Credenciales en: {archivo}")


if __name__ == "__main__":
    main()
