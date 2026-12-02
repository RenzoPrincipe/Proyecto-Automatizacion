"""Genera los datos semilla (inventario, precios, entidades) y documentos de ejemplo.

Uso:  python scripts/seed_data.py
Los CSV de data/seed/ son la "hoja de Google Sheets" simulada que carga el CRM.
"""
from __future__ import annotations

import csv
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from autoland.domain import CONDICIONES, ENTIDADES, MODELOS, SEDES, TIPO_CAMBIO  # noqa: E402

SEED = ROOT / "data" / "seed"
DOCS = ROOT / "data" / "sample_docs"
KNOW = ROOT / "data" / "knowledge"

# Modelos sin stock a propósito (para probar el agente de alternativa)
SIN_STOCK = {"Mazda 3", "Hilux"}


def main() -> None:
    rng = random.Random(7)
    SEED.mkdir(parents=True, exist_ok=True)

    # --- Inventario por sede ---
    rows, n = [], 1
    for modelo, marca, segmento, _ in MODELOS:
        if modelo in SIN_STOCK:
            continue
        for _ in range(rng.randint(1, 3)):
            cond = "seminuevo" if rng.random() < 0.25 else "nuevo"
            rows.append({
                "vin": f"AL{n:05d}",
                "modelo": modelo, "marca": marca, "segmento": segmento,
                "anio": 2026 if cond == "nuevo" else rng.choice([2022, 2023, 2024]),
                "condicion": cond, "color": rng.choice(["blanco", "gris", "negro", "rojo", "azul"]),
                "sede": rng.choice(SEDES), "estado": "disponible",
            })
            n += 1
    with open(SEED / "inventario.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)

    # --- Lista de precios (USD y S/) ---
    with open(SEED / "precios.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["modelo", "condicion", "precio_usd", "precio_pen"])
        for modelo, _, _, base in MODELOS:
            for cond, factor in CONDICIONES.items():
                usd = round(base * factor, -1)
                w.writerow([modelo, cond, int(usd), int(usd * TIPO_CAMBIO)])

    # --- Criterios de las entidades financieras ---
    with open(SEED / "entidades.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["entidad", "ingreso_min", "ratio_cuota_max", "tasa_anual", "plazo_max", "monto_max", "responde"])
        for e in ENTIDADES:
            w.writerow(e)

    # --- Documentos de ejemplo (texto como si viniera del OCR) ---
    DOCS.mkdir(parents=True, exist_ok=True)
    docs = {
        "dni_ana.txt": "REPÚBLICA DEL PERÚ - DOCUMENTO NACIONAL DE IDENTIDAD\nDNI: 45781236\nApellidos: TORRES VEGA\nNombres: ANA LUCÍA\nFecha de nacimiento: 14/03/1991\nDirección: Av. España 1450, Trujillo",
        "boleta_ana.txt": "BOLETA DE PAGO - MARZO 2026\nEmpleador: Agroindustrial La Libertad S.A.C.\nRUC: 20481234567\nTrabajador: Ana Lucía Torres Vega\nDNI: 45781236\nCargo: Jefa de calidad\nIngreso bruto: S/ 6,800.00\nDescuentos: S/ 1,120.00\nNeto a pagar: S/ 5,680.00\nFecha de ingreso: 02/05/2019",
        "dni_luis.txt": "DOCUMENTO NACIONAL DE IDENTIDAD\nDNI 70214589\nApellidos: QUISPE RAMOS\nNombres: LUIS ALBERTO\nNacimiento 22/11/1998",
        "boleta_luis.txt": "BOLETA DE REMUNERACIONES FEB-2026\nEmpresa: Comercial Norteña EIRL\nTrabajador: Luis Alberto Quispe Ramos  DNI 70214589\nRemuneración bruta: S/ 2,300.00\nNeto: S/ 1,980.00\nIngreso a la empresa: 15/01/2025",
        "dni_rosa.txt": "DNI: 41239870\nApellidos: CHÁVEZ PAREDES\nNombres: ROSA ELENA\nDomicilio: Calle Los Pinos 230, Piura",
    }
    for name, text in docs.items():
        (DOCS / name).write_text(text, encoding="utf-8")

    # --- Catálogo para el RAG ---
    KNOW.mkdir(parents=True, exist_ok=True)
    lines = ["# Catálogo Autoland\n"]
    for modelo, marca, segmento, base in MODELOS:
        lines.append(f"- {marca} {modelo}: segmento {segmento}, precio de lista nuevo USD {base:,}; "
                     f"seminuevo desde USD {int(round(base * CONDICIONES['seminuevo'], -1)):,}.")
    (KNOW / "catalogo.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Semilla lista: {len(rows)} vehículos, {len(MODELOS)} modelos, {len(ENTIDADES)} entidades.")


if __name__ == "__main__":
    main()
