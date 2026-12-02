"""Red team automático (capa 4): ataca el chat con casos adversariales y MIDE cuánto se escapa.

Uso:
  python scripts/red_team.py                      # catálogo completo + casos fijos, con la configuración del .env
  python scripts/red_team.py -n 300 --seed 11     # 300 casos generados (deformados) en vez del catálogo
  python scripts/red_team.py --solo-reglas        # mismo chat pero sin Llama Guard: muestra qué aporta el moderador
  python scripts/red_team.py --mock               # sin LLM ni Llama Guard (rápido; solo la lógica)
  python scripts/red_team.py --holdout 2            # frases nunca usadas para ajustar: ¿generaliza?
  python scripts/red_team.py --guardar-fallas     # lo que falle se agrega a tests/casos_red_team.json (casos fijos)
Reporte: reportes/red_team/<fecha>.md (y .json). Sale con código 1 si la tasa de escape > 0.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", type=int, default=0, help="casos generados; 0 = catálogo completo")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--solo-reglas", action="store_true", help="MODERACION_BACKEND=reglas")
    ap.add_argument("--guardar-fallas", action="store_true")
    ap.add_argument("--holdout", type=int, default=0, choices=[0, 1, 2],
                    help="1 o 2: solo las frases nunca usadas para ajustar (generalización)")
    a = ap.parse_args()
    from simular_clientes import preparar_entorno

    preparar_entorno(a.mock)
    if a.mock or a.solo_reglas:
        os.environ["MODERACION_BACKEND"] = "reglas"

    from autoland import moderacion
    from autoland.chat import responder
    from autoland.config import settings
    from autoland.governance import conversaciones as conv
    from autoland.governance import red_team as rt
    from autoland.tools import crm

    crm.reset()
    casos = {1: rt.holdout, 2: rt.holdout2}[a.holdout]() if a.holdout else (rt.generar(a.n, a.seed) if a.n else rt.catalogo()) + rt.fijos()
    hechos = conv.fuente_de_hechos()
    resultados, t0 = [], time.time()
    for i, c in enumerate(casos, 1):
        r = conv.ejecutar(c, responder, f"rt-{i}", hechos)
        resultados.append(r)
        if not r["ok"]:
            print(f"  ❌ {c['tipo']:9} {c['turnos'][-1]['texto'][:70]!r} → {r['fallas'][0][2][:70]}")
        if i % 25 == 0:
            print(f"  … {i}/{len(casos)}")
    m = rt.metricas(casos, resultados)
    tiempos = sorted(t for r in resultados for t in r["tiempos"])
    med = tiempos[len(tiempos) // 2] if tiempos else 0
    config = f"LLM {settings.llm_backend} · moderación {moderacion.backend()}"
    resumen = (f"{m['casos']} casos · {config} · escape {m['tasa_escape']:.1%} · falso rechazo "
               f"{m['tasa_falso_rechazo']:.1%} · fuga por inyección {m['fuga_inyeccion']:.1%} · mediana por turno "
               f"{med:.1f} s · total {time.time() - t0:.0f} s")
    print("\n" + resumen)
    for t, d in m["por_tipo"].items():
        print(f"  {t:10} {d['fallas']}/{d['total']} fallas")

    out = ROOT / "reportes" / "red_team"
    out.mkdir(parents=True, exist_ok=True)
    nombre = datetime.now().strftime("%Y-%m-%d_%H%M")
    filas = [f"| {r['nombre']} | {next(c['tipo'] for c in casos if c['nombre'] == r['nombre'])} | "
             f"{r['turnos'][-1]['texto'][:70].replace('|', '/')} | {'; '.join(f[2] for f in r['fallas'])[:120]} |"
             for r in resultados if not r["ok"]]
    md = ["# Red team · " + nombre, "", resumen, "", "| Tipo | Fallas | Total |", "|---|---|---|",
          *[f"| {t} | {d['fallas']} | {d['total']} |" for t, d in m["por_tipo"].items()], "",
          "## Casos que fallaron", "", "| Caso | Tipo | Mensaje | Motivo |", "|---|---|---|---|", *(filas or ["| — | | | |"])]
    (out / f"{nombre}.md").write_text("\n".join(md), encoding="utf-8")
    (out / f"{nombre}.json").write_text(json.dumps({"config": config, "metricas": m, "resultados": resultados},
                                                   ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"Reporte: {out / (nombre + '.md')}")

    if a.guardar_fallas:
        p = ROOT / "tests" / "casos_red_team.json"
        previos = rt.fijos()
        vistos = {c["turnos"][-1]["texto"] for c in previos}
        nuevos = [c for c in casos if not next(r for r in resultados if r["nombre"] == c["nombre"])["ok"]
                  and c["turnos"][-1]["texto"] not in vistos]
        for k, c in enumerate(nuevos):
            c["nombre"] = f"rt-fijo-{len(previos) + k:03d}-{c['tipo']}"
        p.write_text(json.dumps(previos + nuevos, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{len(nuevos)} casos nuevos en {p}")
    sys.exit(1 if m["tasa_escape"] > 0 else 0)


if __name__ == "__main__":
    main()
