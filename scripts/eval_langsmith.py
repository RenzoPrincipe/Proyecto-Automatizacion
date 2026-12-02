"""Evaluación continua con LangSmith (S09): dataset + experimento + evaluadores (exactitud y LLM-as-judge).

Uso:
  python scripts/eval_langsmith.py --local --limit 30        # sin LangSmith: corre los evaluadores aquí
  python scripts/eval_langsmith.py --limit 100               # LangSmith (requiere LANGSMITH_API_KEY)
  python scripts/eval_langsmith.py --tareas intencion mensaje

En LangSmith crea/actualiza el dataset `autoland-eval` con data/sim/eval.jsonl y lanza un experimento:
cada ejemplo se resuelve con la cadena LCEL `prompt | llm | parser` y se califica con
governance.evaluacion.EVALUADORES. Los resultados quedan en la pestaña Experiments del proyecto.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from autoland.config import env  # noqa: E402
from autoland.governance.evaluacion import EVALUADORES  # noqa: E402

DATASET = "autoland-eval"


def cargar(limit: int, tareas: list[str] | None) -> list[dict]:
    filas = [json.loads(x) for x in open(ROOT / "data" / "sim" / "eval.jsonl", encoding="utf-8")]
    if tareas:
        filas = [f for f in filas if f["tarea"] in tareas]
    return filas[:limit] if limit else filas


def ejemplo(d: dict) -> tuple[dict, dict]:
    entradas = {"tarea": d["tarea"], "system": d["prompt"][0]["content"], "user": d["prompt"][1]["content"]}
    return entradas, {"salida": d["completion"][0]["content"]}


def objetivo():
    """Sistema bajo prueba: la cadena LCEL con el mismo formato [system, user] del entrenamiento."""
    from langchain_core.output_parsers import StrOutputParser
    from langchain_core.prompts import ChatPromptTemplate

    from autoland.llm import get_llm

    cadena = ChatPromptTemplate.from_messages([("system", "{system}"), ("human", "{user}")]) | get_llm() | StrOutputParser()

    def resolver(inputs: dict) -> dict:
        return {"salida": cadena.invoke({"system": inputs["system"], "user": inputs["user"]})}

    return resolver


def local(filas: list[dict]) -> None:
    resolver = objetivo()
    notas: dict[str, list[float]] = {}
    for i, d in enumerate(filas, 1):
        entradas, ref = ejemplo(d)
        out = resolver(entradas)
        for ev in EVALUADORES:
            r = ev(entradas, out, ref)
            if r["score"] is not None:
                notas.setdefault(f"{d['tarea']}/{r['key']}", []).append(float(r["score"]))
        if i % 10 == 0:
            print(f"  {i}/{len(filas)}…")
    print(json.dumps({k: {"n": len(v), "media": round(statistics.mean(v), 3)} for k, v in sorted(notas.items())},
                     indent=2, ensure_ascii=False))


def langsmith(filas: list[dict], prefijo: str) -> None:
    from langsmith import Client, evaluate

    client = Client()
    if not client.has_dataset(dataset_name=DATASET):
        client.create_dataset(DATASET, description="Autoland · eval.jsonl (tareas de AutolandLLM)")
    ds = client.read_dataset(dataset_name=DATASET)
    existentes = {json.dumps(e.inputs, sort_keys=True) for e in client.list_examples(dataset_id=ds.id)}
    nuevos = [ejemplo(d) for d in filas]
    nuevos = [(i, o) for i, o in nuevos if json.dumps(i, sort_keys=True) not in existentes]
    if nuevos:
        client.create_examples(inputs=[i for i, _ in nuevos], outputs=[o for _, o in nuevos], dataset_id=ds.id)
    print(f"Dataset {DATASET}: {len(existentes) + len(nuevos)} ejemplos ({len(nuevos)} nuevos)")
    res = evaluate(objetivo(), data=DATASET, evaluators=EVALUADORES, experiment_prefix=prefijo, max_concurrency=2,
                   metadata={"llm_backend": env("LLM_BACKEND", "hf")})
    print("Experimento:", res.experiment_name)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", action="store_true", help="evaluar sin LangSmith")
    ap.add_argument("--limit", type=int, default=50)
    ap.add_argument("--tareas", nargs="*")
    ap.add_argument("--prefijo", default="autoland")
    a = ap.parse_args()
    filas = cargar(a.limit, a.tareas)
    if a.local or not env("LANGSMITH_API_KEY"):
        if not a.local:
            print("LANGSMITH_API_KEY no configurada: se evalúa en local.")
        local(filas)
    else:
        langsmith(filas, a.prefijo)


if __name__ == "__main__":
    main()
