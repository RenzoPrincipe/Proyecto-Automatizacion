"""POLÍTICA determinista: umbrales, plazos, criterios y permisos por rol.
Regla: una probabilidad nunca concede autorización (los permisos y umbrales de negocio no dependen de p)."""
from __future__ import annotations

from autoland.config import policy

ROLES = {"cliente", "asesor", "jefe", "analista"}


def puede(rol: str, accion: str) -> bool:
    return rol in policy()["permisos"].get(accion, [])


def roles_de(accion: str) -> list[str]:
    return policy()["permisos"].get(accion, [])


def descuento_requiere_jefe(descuento_pct: float) -> bool:
    return float(descuento_pct or 0) > policy()["reserva"]["umbral_descuento_pct"]


def cuota_mensual(monto: float, tasa_anual_pct: float, meses: int) -> float:
    i = tasa_anual_pct / 100 / 12
    if meses <= 0:
        return monto
    if i == 0:
        return monto / meses
    return monto * i / (1 - (1 + i) ** -meses)


def elegibles(expediente: dict, entidades: list[dict]) -> dict[str, dict]:
    """Filtra entidades por sus criterios y devuelve el detalle de cada evaluación."""
    out = {}
    monto = float(expediente["monto_financiar"])
    ingreso = float(expediente["ingreso_mensual"])
    plazo = int(expediente["plazo_meses"])
    for e in entidades:
        cuota = cuota_mensual(monto, float(e["tasa_anual"]), plazo)
        ratio = cuota / ingreso if ingreso else 9
        motivos = []
        if ingreso < float(e["ingreso_min"]):
            motivos.append(f"ingreso menor al mínimo (S/ {e['ingreso_min']})")
        if ratio > float(e["ratio_cuota_max"]):
            motivos.append(f"cuota/ingreso {ratio:.0%} supera {float(e['ratio_cuota_max']):.0%}")
        if plazo > int(e["plazo_max"]):
            motivos.append(f"plazo mayor a {e['plazo_max']} meses")
        if monto > float(e["monto_max"]):
            motivos.append("monto mayor al máximo")
        out[e["entidad"]] = {"elegible": not motivos, "motivos": motivos, "cuota": round(cuota, 2),
                             "ratio": round(ratio, 3), "tasa_anual": float(e["tasa_anual"])}
    return out


def puntajes_entidad(evaluacion: dict[str, dict], criterios: list[dict]) -> dict[str, float]:
    """Puntaje determinista de cada entidad (compartido por A6 y por el generador de datos)."""
    out = {}
    for nombre, ev in evaluacion.items():
        crit = next(e for e in criterios if e["entidad"] == nombre)
        holgura = float(crit["ratio_cuota_max"]) - ev["ratio"]
        out[nombre] = (3.0 if ev["elegible"] else -2.0) + 10 * holgura - 0.25 * ev["tasa_anual"]
    return out


def resumen_expediente(exp: dict) -> dict:
    """Vista compacta del expediente que ve el LLM (sin datos personales)."""
    return {"monto_financiar": round(float(exp["monto_financiar"])), "ingreso_mensual": round(float(exp["ingreso_mensual"])),
            "plazo_meses": int(exp["plazo_meses"])}
