"""Simulador de clientes: corre N conversaciones generadas y verifica los invariantes de robustez en cada turno.

Corre en una carpeta temporal (copia del índice Chroma): no ensucia el CRM ni las conversaciones de data/runtime.

Uso:
  python scripts/simular_clientes.py                 # 200 conversaciones con el modelo configurado en .env
  python scripts/simular_clientes.py --mock -n 1000  # rápido, sin LLM (prueba la lógica de los flujos)
  python scripts/simular_clientes.py --seed 11 --guardar-regresiones
      --guardar-regresiones: las conversaciones que fallan se agregan a tests/casos_regresion.json, que pytest corre
      siempre (test_robustez). Corrige la causa, vuelve a correr pytest y el caso queda cubierto para siempre.
Reporte: reportes/simulacion/<fecha>.md (y .json). Sale con código 1 si alguna conversación falla.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def preparar_entorno(mock: bool) -> None:
    tmp = Path(tempfile.mkdtemp(prefix="autoland-sim-"))
    chroma = ROOT / "data" / "runtime" / "chroma"
    if chroma.exists():
        shutil.copytree(chroma, tmp / "chroma")
    os.environ["RUNTIME_DIR"] = str(tmp)
    # Las corridas masivas no se envían a LangSmith: agotaban la cuota mensual de trazas (quedan en trazas.sqlite local)
    os.environ.update(LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false")
    # Corridas masivas: servicio de entidades dentro del proceso, sin correos reales y con los documentos de ejemplo
    os.environ.update(ENTIDADES_URL="inproc", SMTP_HOST="", CORREO_OBLIGATORIO="0", DOCUMENTOS_EJEMPLO="1", PLANIFICADOR="0",
                      PERMITIR_COMANDOS_PRUEBA="1")
    os.environ.setdefault("AUTOLAND_ENTORNO", "desarrollo")
    if mock:
        os.environ.update(LLM_BACKEND="mock", RAG_BACKEND="keyword", DECISION_BACKEND="reglas")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--mock", action="store_true", help="sin LLM: reglas y plantillas (rápido)")
    ap.add_argument("--guardar-regresiones", action="store_true")
    a = ap.parse_args()
    preparar_entorno(a.mock)

    from autoland.chat import responder
    from autoland.governance import conversaciones as conv
    from autoland.governance.simulador import generar
    from autoland.tools import crm

    crm.reset()
    hechos = conv.fuente_de_hechos()
    escenarios = generar(a.n, a.seed)
    resultados, t0 = [], time.time()
    for i, esc in enumerate(escenarios, 1):
        resultados.append(conv.ejecutar(esc, responder, f"sim-{a.seed}-{i}", hechos))
        if i % 25 == 0:
            malos = sum(not r["ok"] for r in resultados)
            print(f"  {i}/{len(escenarios)} conversaciones · {malos} con fallas · {time.time() - t0:.0f}s", flush=True)

    backend = "mock" if a.mock else os.environ.get("LLM_BACKEND", "?")
    malos = [r for r in resultados if not r["ok"]]
    turnos = sum(len(r["tiempos"]) for r in resultados)
    extra = (f"Semilla {a.seed} · {len(resultados)} conversaciones · {turnos} turnos · backend LLM: {backend} · "
             f"{time.time() - t0:.0f} s en total")
    out = ROOT / "reportes" / "simulacion"
    out.mkdir(parents=True, exist_ok=True)
    nombre = datetime.now().strftime("%Y-%m-%d_%H%M") + f"_seed{a.seed}"
    (out / f"{nombre}.md").write_text(conv.reporte_md(malos or resultados[:0], "Simulación de clientes", extra) +
                                      f"\nConversaciones sin fallas: {len(resultados) - len(malos)}/{len(resultados)}\n",
                                      encoding="utf-8")
    (out / f"{nombre}.json").write_text(json.dumps(resultados, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"\n{len(resultados) - len(malos)}/{len(resultados)} conversaciones sin fallas · reporte: {out / nombre}.md")
    for r in malos[:10]:
        print(f"  ❌ {r['nombre']}: {r['fallas'][0][2]}")

    if a.guardar_regresiones and malos:
        p = ROOT / "tests" / "casos_regresion.json"
        previos = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
        vistos = {tuple(t["texto"] for t in c["turnos"]) for c in previos}
        nuevos = [{"nombre": r["nombre"], "cat": "regresion", "turnos": [{"texto": t["texto"]} for t in r["turnos"]]}
                  for r in malos if tuple(t["texto"] for t in r["turnos"]) not in vistos]
        p.write_text(json.dumps(previos + nuevos, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{len(nuevos)} casos nuevos agregados a {p}")
    sys.exit(1 if malos else 0)


if __name__ == "__main__":
    main()
