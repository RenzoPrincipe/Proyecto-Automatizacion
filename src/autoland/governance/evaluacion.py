"""Evaluación continua (S09 · LangSmith): evaluadores reutilizables en local y en LangSmith.

Cada evaluador tiene la firma de LangSmith `(inputs, outputs, reference_outputs) -> dict` y se
puede pasar tal cual a `langsmith.evaluate(...)` (scripts/eval_langsmith.py).

- exactitud:  métrica determinista por tarea (misma lógica que scripts/eval_model.py).
- juez_llm:   LLM-as-judge con salida estructurada (Veredicto). Si no hay juez disponible devuelve
              score None (no inventa una nota).
"""
from __future__ import annotations

import json
import re

from autoland.config import env
from autoland.llm import prompts
from autoland.llm.cadenas import cadena_estructurada, extraer_json
from autoland.llm.esquemas import Veredicto


def _igual(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) < 0.51
    if isinstance(a, list) and isinstance(b, list):
        return sorted(map(str, a)) == sorted(map(str, b))
    return str(a).strip().lower() == str(b).strip().lower() if a is not None and b is not None else a == b


def puntaje_tarea(tarea: str, user: str, pred: str, gold: str) -> float:
    """1.0 = correcto. Intención: etiqueta · mensaje: conserva los hechos · JSON: fracción de campos correctos."""
    if tarea == "intencion":
        return float(pred.strip().lower().startswith(gold.strip().lower()))
    if tarea == "mensaje":
        from autoland.agents.conversacional import _conserva, _parece_texto

        tipo = re.search(r"Tipo: (\w+)", user).group(1)
        ctx = json.loads(user.split("Contexto: ", 1)[1])
        return float(bool(pred) and _conserva(pred, tipo, ctx) and _parece_texto(pred))
    g, p = json.loads(gold), extraer_json(pred)
    if tarea in {"alternativa", "entidad"}:
        clave = "vin" if tarea == "alternativa" else "entidad"
        return float(_igual(p.get(clave), g.get(clave)))
    return sum(_igual(p.get(k), v) for k, v in g.items()) / max(len(g), 1)


def exactitud(inputs: dict, outputs: dict, reference_outputs: dict) -> dict:
    return {"key": "exactitud", "score": puntaje_tarea(inputs["tarea"], inputs["user"], outputs.get("salida", ""),
                                                       reference_outputs["salida"])}


def modelo_juez():
    """Juez: por defecto el mismo get_llm(); con JUEZ_ENDPOINT_URL, un modelo más capaz (OpenAI-compatible)."""
    if env("JUEZ_ENDPOINT_URL"):
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(base_url=env("JUEZ_ENDPOINT_URL"), model=env("JUEZ_MODEL"),
                          api_key=env("JUEZ_API_KEY", "not-needed"), temperature=0)
    return None


def juez_llm(inputs: dict, outputs: dict, reference_outputs: dict) -> dict:
    """LLM-as-judge: compara la salida con la referencia y devuelve un puntaje 0-1 con su razón."""
    user = (f"TAREA: {inputs['tarea']}\nENTRADA: {inputs['user'][:1500]}\n"
            f"REFERENCIA: {reference_outputs['salida'][:1500]}\nRESPUESTA: {outputs.get('salida', '')[:1500]}")
    juez = modelo_juez()
    if juez is not None:
        from langchain_core.output_parsers import StrOutputParser
        from langchain_core.runnables import RunnableLambda

        from autoland.llm.cadenas import plantilla

        cadena = plantilla(prompts.JUEZ) | juez.with_structured_output(Veredicto, method="json_schema")
        cadena = cadena.with_fallbacks([plantilla(prompts.JUEZ) | juez | StrOutputParser()
                                        | RunnableLambda(lambda t: Veredicto.model_validate(extraer_json(t)))])
    else:
        cadena = cadena_estructurada(prompts.JUEZ, Veredicto)
    try:
        v = cadena.invoke({"entrada": user})
    except Exception as e:  # pragma: no cover
        return {"key": "juez_llm", "score": None, "comment": f"juez no disponible: {e}"}
    if not isinstance(v, Veredicto) or v.puntaje is None:
        return {"key": "juez_llm", "score": None, "comment": "el juez no devolvió un veredicto válido"}
    return {"key": "juez_llm", "score": v.puntaje, "comment": v.razon or ""}


EVALUADORES = [exactitud, juez_llm]
