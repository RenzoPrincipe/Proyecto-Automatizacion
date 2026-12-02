"""Publica las tablas del CRM simulado (inventario, consultas, expedientes, alertas) en Google Sheets.

El prototipo usa SQLite como motor (bloqueo atómico) y Google Sheets como vista del CRM.
Requisitos: pip install gspread · cuenta de servicio de Google con acceso a la hoja
  .env -> GSHEETS_SPREADSHEET_ID=...  GOOGLE_APPLICATION_CREDENTIALS=ruta/credenciales.json
Uso:  python scripts/export_gsheets.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from autoland.config import env  # noqa: E402
from autoland.tools import crm  # noqa: E402

TABLAS = ["inventario", "consultas", "expedientes", "alertas", "entidades", "precios"]


def main() -> None:
    import gspread

    sid = env("GSHEETS_SPREADSHEET_ID")
    if not sid:
        raise SystemExit("Configura GSHEETS_SPREADSHEET_ID en .env")
    hoja = gspread.service_account(filename=env("GOOGLE_APPLICATION_CREDENTIALS")).open_by_key(sid)
    for t in TABLAS:
        cur = crm.conn().execute(f"SELECT * FROM {t}")
        cols = [c[0] for c in cur.description]
        filas = [cols] + [["" if v is None else v for v in r] for r in cur.fetchall()]
        try:
            ws = hoja.worksheet(t)
            ws.clear()
        except gspread.WorksheetNotFound:
            ws = hoja.add_worksheet(t, rows=max(len(filas), 10), cols=len(cols))
        ws.update(filas, "A1")
        print(f"{t}: {len(filas) - 1} filas")


if __name__ == "__main__":
    main()
