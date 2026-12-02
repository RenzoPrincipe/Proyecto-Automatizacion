"""Evalúa AutolandLLM sobre data/sim/eval.jsonl (12 % reservado) por tarea.

Métricas: intención (exactitud) · extracción (JSON válido y exactitud por campo) · alternativa y entidad
(acierto de la elección) · mensajes (conserva los hechos y es texto limpio).

Uso:
  python scripts/eval_model.py                    # modelo configurado en .env (base + adaptador QLoRA)
  python scripts/eval_model.py --reglas           # línea base sin LLM (reglas y plantillas)
  python scripts/eval_model.py --limit 100
Compara la corrida con y sin adaptador renombrando temporalmente models/adapters/ (o ADAPTER_DIR=ninguno).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from autoland.agents import extraccion as ex  # noqa: E402
from autoland.agents.conversacional import _conserva, _parece_texto, plantilla  # noqa: E402
from autoland.decision import rules  # noqa: E402


def parse_json(t: str) -> dict | None:
    m = re.search(r"\{.*\}", t or "", re.S)
    try:
        return json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        return None


def igual(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) < 0.51
    if isinstance(a, list) and isinstance(b, list):
        return sorted(map(str, a)) == sorted(map(str, b))
    return str(a).strip().lower() == str(b).strip().lower() if a is not None and b is not None else a == b


def predecir_reglas(d: dict) -> str:
    user = d["prompt"][1]["content"]
    t = d["tarea"]
    if t == "intencion":
        dist = rules.classify("intencion", user)
        return max(dist, key=dist.get)
    if t == "extraer_consulta":
        return json.dumps(ex.reglas_consulta(user))
    if t == "extraer_solicitud":
        return json.dumps(ex.reglas_solicitud(user))
    if t == "extraer_documento":
        return json.dumps(ex.reglas_documento(user))
    if t == "mensaje":
        tipo = re.search(r"Tipo: (\w+)", user).group(1)
        return plantilla(tipo, json.loads(user.split("Contexto: ", 1)[1]))
    return "{}"  # alternativa/entidad: la regla vive en el agente (puntaje), no se compara aquí


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reglas", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--concurrencia", type=int, default=4, help="max_concurrency del batch LCEL")
    a = ap.parse_args()
    filas = [json.loads(x) for x in open(ROOT / "data" / "sim" / "eval.jsonl", encoding="utf-8")]
    if a.limit:
        filas = filas[: a.limit]
    preds: list[str] | None = None
    if not a.reglas:
        # Cadena LCEL  prompt | llm | parser  ejecutada en lote (Runnable.batch). El system y el user van
        # como variables, así el formato es idéntico al de entrenamiento.
        from langchain_core.output_parsers import StrOutputParser
        from langchain_core.prompts import ChatPromptTemplate

        from autoland.llm import get_llm

        cadena = ChatPromptTemplate.from_messages([("system", "{system}"), ("human", "{user}")]) | get_llm() | StrOutputParser()
        entradas = [{"system": d["prompt"][0]["content"], "user": d["prompt"][1]["content"]} for d in filas]
        print(f"Evaluando {len(entradas)} ejemplos en lote (max_concurrency={a.concurrencia})…")
        preds = [p if isinstance(p, str) else "" for p in
                 cadena.batch(entradas, config={"max_concurrency": a.concurrencia}, return_exceptions=True)]
    m: dict[str, dict] = defaultdict(lambda: defaultdict(float))
    for i, d in enumerate(filas, 1):
        t = d["tarea"]
        if a.reglas and t in {"alternativa", "entidad"}:
            continue  # en reglas la elección la hace el puntaje determinista del agente (siempre coincide)
        gold = d["completion"][0]["content"]
        pred = predecir_reglas(d) if preds is None else preds[i - 1]
        r = m[t]
        r["n"] += 1
        if t == "intencion":
            r["exactitud"] += pred.strip().lower().startswith(gold)
        elif t == "mensaje":
            user = d["prompt"][1]["content"]
            tipo = re.search(r"Tipo: (\w+)", user).group(1)
            ctx = json.loads(user.split("Contexto: ", 1)[1])
            r["conserva_hechos"] += _conserva(pred, tipo, ctx)
            r["texto_limpio"] += _parece_texto(pred)
        else:
            g, p = json.loads(gold), parse_json(pred)
            r["json_valido"] += p is not None
            p = p or {}
            if t in {"alternativa", "entidad"}:
                clave = "vin" if t == "alternativa" else "entidad"
                r["acierto"] += igual(p.get(clave), g.get(clave))
            else:
                r["campos_ok"] += sum(igual(p.get(k), v) for k, v in g.items()) / len(g)
                r["exacto"] += all(igual(p.get(k), v) for k, v in g.items())
        if i % 50 == 0:
            print(f"  {i}/{len(filas)}…")
    reporte = {t: {k: (round(v / r["n"], 3) if k != "n" else int(v)) for k, v in r.items()} for t, r in m.items()}
    print(json.dumps(reporte, indent=2, ensure_ascii=False))
    nombre = "eval_reglas.json" if a.reglas else "eval_modelo.json"
    (ROOT / "data" / "sim" / nombre).write_text(json.dumps(reporte, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
