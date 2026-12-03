"""Genera documentos de DEMO en PDF (persona ficticia) para probar la subida real de documentos (INT-04).

Uso:  python scripts/documentos_demo.py    ->  data/demo_docs/*.pdf
Los datos son inventados: no corresponden a ninguna persona real. En el chat, súbelos con el clip 📎.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from autoland.tools.pdf_texto import pdf_de_texto

PERSONAS = {
    "carla": {"dni": "47213598", "apellidos": "MENDOZA RIOS", "nombres": "CARLA PATRICIA", "nacimiento": "22/08/1993",
              "direccion": "Jr. Pizarro 812, Trujillo", "empleador": "Distribuidora Costa Norte S.A.C.",
              "ruc": "20512345678", "cargo": "Analista contable", "bruto": "5,100.00", "descuentos": "900.00",
              "neto": "4,200.00", "ingreso": "15/01/2020", "mes": "OCTUBRE 2026"},
    "jorge": {"dni": "41987654", "apellidos": "SALAZAR QUISPE", "nombres": "JORGE LUIS", "nacimiento": "03/02/1985",
              "direccion": "Av. Grau 455, Piura", "empleador": "Agroexportadora Piura S.A.",
              "ruc": "20587654321", "cargo": "Supervisor de planta", "bruto": "3,000.00", "descuentos": "520.00",
              "neto": "2,480.00", "ingreso": "10/06/2018", "mes": "OCTUBRE 2026"},
}


def main() -> None:
    out = ROOT / "data" / "demo_docs"
    out.mkdir(parents=True, exist_ok=True)
    for clave, p in PERSONAS.items():
        nombre_completo = f"{p['nombres'].title()} {p['apellidos'].title()}"
        dni = ["REPUBLICA DEL PERU - DOCUMENTO NACIONAL DE IDENTIDAD", f"DNI: {p['dni']}", f"Apellidos: {p['apellidos']}",
               f"Nombres: {p['nombres']}", f"Fecha de nacimiento: {p['nacimiento']}", f"Direccion: {p['direccion']}",
               "", "DOCUMENTO DE DEMOSTRACION - DATOS FICTICIOS"]
        boleta = [f"BOLETA DE PAGO - {p['mes']}", f"Empleador: {p['empleador']}", f"RUC: {p['ruc']}",
                  f"Trabajador: {nombre_completo}", f"DNI: {p['dni']}", f"Cargo: {p['cargo']}",
                  f"Ingreso bruto: S/ {p['bruto']}", f"Descuentos: S/ {p['descuentos']}", f"Neto a pagar: S/ {p['neto']}",
                  f"Fecha de ingreso: {p['ingreso']}", "", "DOCUMENTO DE DEMOSTRACION - DATOS FICTICIOS"]
        (out / f"dni_{clave}.pdf").write_bytes(pdf_de_texto(dni))
        (out / f"boleta_{clave}.pdf").write_bytes(pdf_de_texto(boleta))
        print(f"{clave}: DNI {p['dni']}, neto S/ {p['neto']} -> dni_{clave}.pdf, boleta_{clave}.pdf")
    print(f"Listo: {out}")


if __name__ == "__main__":
    main()
