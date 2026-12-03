"""A3 (Alternativa) y A6 (Entidad) · Agentes de Decisión.

La elección es un puntaje determinista sobre datos del CRM convertido en probabilidad
(decide_puntajes); el LLM solo redacta el motivo. La política fija qué es crítico.
"""
from __future__ import annotations

import json
import re


from autoland.config import env, policy
from autoland.decision import Decision, decide_puntajes
from autoland.decision.politica import elegibles, puntajes_entidad, resumen_expediente
from autoland.domain import modelo_info
from autoland.llm import estructurado, prompts
from autoland.llm.esquemas import AlternativaPropuesta, EntidadPropuesta
from autoland.tools import crm


class FalloAgente(Exception):
    pass


# Formato de entrada del LLM (idéntico en generate_data.py)
def prompt_alternativa(modelo: str, segmento: str | None, precio_usd: float, inventario: list[dict]) -> str:
    return f"Modelo pedido: {modelo} ({segmento}, US$ {int(precio_usd)})\nInventario: {json.dumps(inventario, ensure_ascii=False)}"


def prompt_entidad(expediente: dict, evaluacion: dict) -> str:
    ev = {k: {"elegible": v["elegible"], "cuota": v["cuota"], "ratio": v["ratio"], "tasa_anual": v["tasa_anual"],
              "motivos": v["motivos"]} for k, v in evaluacion.items()}
    return f"Expediente: {json.dumps(expediente)}\nEvaluación: {json.dumps(ev, ensure_ascii=False)}"


def sugerir_alternativa(modelo: str, condicion: str | None = None) -> tuple[Decision, dict | None, str]:
    if env("ALTERNATIVA_FALLA", "0") == "1":
        raise FalloAgente("El agente de alternativa no respondió")
    info = modelo_info(modelo) or {}
    precio_ref = info.get("precio_usd", 0)
    candidatos = []
    for v in crm.inventario_disponible(info.get("segmento")):
        if v["modelo"] == modelo:
            continue
        p = crm.precio(v["modelo"], v["condicion"])
        if not p or not precio_ref:
            continue
        dif = abs(p["precio_usd"] - precio_ref) / precio_ref
        if dif > 0.35:
            continue
        score = 4 * (1 - dif) + (0.4 if v["condicion"] == (condicion or "nuevo") else 0) \
            + (0.3 if v["marca"] == info.get("marca") else 0)
        candidatos.append((v, p, score))
    if not candidatos:
        return Decision("alternativa", None, 0.0, {}, "puntaje", "escala", {"modelo": modelo}), None, \
            "no hay vehículos del mismo segmento en un rango de precio similar"
    d = decide_puntajes("alternativa", {v["vin"]: s for v, _, s in candidatos}, temperatura=0.5,
                        evidencia={"modelo_pedido": modelo, "segmento": info.get("segmento"), "n_candidatos": len(candidatos)})
    v, p, _ = next(c for c in candidatos if c[0]["vin"] == d.opcion)
    motivo = f"mismo segmento ({v['segmento']}) y precio cercano (US$ {int(p['precio_usd']):,} frente a US$ {precio_ref:,})"
    inv = [{"vin": c[0]["vin"], "modelo": c[0]["modelo"], "segmento": c[0]["segmento"], "condicion": c[0]["condicion"],
            "precio_usd": int(c[1]["precio_usd"])}
           for c in candidatos]
    llm = estructurado(prompts.ALTERNATIVA, prompt_alternativa(modelo, info.get("segmento"), precio_ref, inv),
                       AlternativaPropuesta)
    if llm and llm.vin == v["vin"] and llm.motivo and len(llm.motivo) > 10:  # el LLM solo redacta el motivo
        motivo = llm.motivo
    return d, v, motivo


def elegir_entidad(expediente: dict) -> tuple[Decision, dict]:
    if env("DECISION_FALLA", "0") == "1":
        raise FalloAgente("El agente de decisión no respondió")
    criterios = crm.entidades()
    evaluacion = elegibles(expediente, criterios)
    puntajes = puntajes_entidad(evaluacion, criterios)
    d = decide_puntajes("entidad", puntajes, temperatura=0.35, evidencia={"evaluacion": evaluacion})
    critica = float(expediente["monto_financiar"]) > policy()["credito"]["monto_critico"]
    if critica or not evaluacion[d.opcion]["elegible"]:
        d.ruta = "revision"
    d.evidencia["critica"] = critica
    ev = evaluacion[d.opcion]
    motivo = (f"cumple sus criterios con cuota estimada de S/ {ev['cuota']:,.2f} ({ev['ratio']:.0%} del ingreso) "
              f"a {ev['tasa_anual']}% anual" if ev["elegible"] else "ninguna entidad cumple todos sus criterios: " +
              "; ".join(ev["motivos"]))
    llm = estructurado(prompts.ENTIDAD, prompt_entidad(resumen_expediente(expediente), evaluacion), EntidadPropuesta)
    redactado = (llm.motivo or "").strip().strip("«»\"'.,; ") if llm and llm.entidad == d.opcion else ""
    fuente = re.sub(r"\D", "", json.dumps(evaluacion, default=str))
    if len(redactado) > 10 and all(c in fuente for c in re.findall(r"\d+", redactado.replace(",", ""))):
        motivo = redactado  # el LLM solo redacta el motivo; sin cifras que no estén en la evaluación
    return d, {"entidad": d.opcion, "motivo": motivo, "evaluacion": evaluacion}
