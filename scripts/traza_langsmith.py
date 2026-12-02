"""Ejecuta una conversación de demostración y genera el log de trazas (formato de LangSmith), milisegundo a milisegundo.

    python scripts/traza_langsmith.py                 # sin cuenta: traza local
    python scripts/traza_langsmith.py --escenario reserva
    python scripts/traza_langsmith.py --backend ollama   # con el modelo entrenado (cuando esté)

Qué hace:
1. Corre la conversación en un CRM temporal (no toca data/runtime): por defecto, el mensaje con dos intenciones
   (reserva + crédito), la confirmación del cliente y una consulta general con tool calling.
2. Captura cada *run* que generan LangChain/LangGraph (grafo, subgrafos, nodos, cadenas LCEL, LLM, herramientas,
   parsers): los mismos runs, con los mismos ids y tiempos, que recibe LangSmith.
3. Escribe en `reportes/langsmith/`:
   - `traza_<fecha>.log`: árbol de ejecución con la hora de inicio (ms), el desfase desde el inicio y la duración de cada paso.
   - `traza_<fecha>.json`: los mismos runs con entradas y salidas resumidas.
   Los datos personales (DNI, celular, correo) se enmascaran con `knowledge/pii.py`.
4. Si hay `LANGSMITH_API_KEY` (en `.env` o en el entorno), además envía la traza a LangSmith, al proyecto
   `LANGSMITH_PROJECT` (por defecto `autoland`), con los datos personales enmascarados, y deja el enlace en el log.

No necesita el modelo entrenado: con --backend mock (por defecto) la traza muestra la misma
estructura de agentes; solo cambia quién responde dentro del eslabón `llm`.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

ESCENARIOS = {
    "multi": [
        "Quiero reservar un Corolla en Piura y financiarlo: soy Ana Torres, DNI 45781236, gano 5680 soles, "
        "inicial de 20000 a 48 meses, adjunto dni_ana.txt y boleta_ana.txt",
        "sí, confirmo",
        "¿Cuál es el horario de atención en las sedes?",   # consulta general: tool calling + herramientas
    ],
    "reserva": [
        "Hola, quiero reservar un Tucson en Trujillo con 3% de descuento por whatsapp",
        "sí, confirmo",
    ],
}


def _preparar_entorno(backend: str) -> None:
    os.environ["RUNTIME_DIR"] = tempfile.mkdtemp(prefix="autoland-traza-")   # CRM y checkpoints temporales
    os.environ.setdefault("RETRY_WAIT_SECONDS", "0")
    os.environ["LLM_BACKEND"] = backend          # explícito: no depende de lo que diga .env
    if backend == "mock":                        # sin GPU ni descargas
        os.environ["RAG_BACKEND"] = "keyword"
    os.environ["LANGSMITH_TRACING"] = "false"   # el envío lo hace el LangChainTracer de este script (con PII enmascarada)
    os.environ["LANGCHAIN_TRACING_V2"] = "false"


def _ms(t: datetime) -> str:
    return t.astimezone().strftime("%Y-%m-%d %H:%M:%S.") + f"{t.astimezone().microsecond // 1000:03d}"


def _resumen(valor, largo: int = 140) -> str:
    from autoland.knowledge.pii import enmascarar

    if valor is None:
        return ""
    if isinstance(valor, dict) and len(valor) == 1:
        valor = next(iter(valor.values()))
    try:
        texto = valor if isinstance(valor, str) else json.dumps(valor, ensure_ascii=False, default=str)
    except Exception:
        texto = str(valor)
    texto = enmascarar(" ".join(texto.split()))
    return texto if len(texto) <= largo else texto[: largo - 1] + "…"


def _recorrer(run, nivel: int = 0):
    """Recorre el árbol en orden de inicio. Un hijo con el mismo nombre que su padre (la cadena interna de
    `with_fallbacks` hereda el run_name) se omite en el log para no repetir la línea; sí queda en el JSON."""
    yield nivel, run
    for hijo in sorted(run.child_runs or [], key=lambda r: (r.start_time, r.dotted_order or "")):
        if hijo.name == run.name and hijo.child_runs:
            for nieto in sorted(hijo.child_runs, key=lambda r: (r.start_time, r.dotted_order or "")):
                yield from _recorrer(nieto, nivel + 1)
        else:
            yield from _recorrer(hijo, nivel + 1)


def _anonimizador():
    from langsmith.anonymizer import create_anonymizer

    from autoland.knowledge.pii import PATRONES

    return create_anonymizer([{"pattern": p.pattern, "replace": r} for p, r in PATRONES])


class Registro:
    """Tracer de LangChain que guarda todos los runs (mismo objeto Run que recibe LangSmith)."""

    def __new__(cls):
        from langchain_core.tracers.base import BaseTracer

        class _Registro(BaseTracer):
            name = "registro_autoland"

            def __init__(self):
                super().__init__()
                self.todos: dict = {}

            def _start_trace(self, run):
                super()._start_trace(run)
                self.todos[run.id] = run

            def _persist_run(self, run):
                pass

        return _Registro()


def _arbol(todos: dict) -> list:
    """Reconstruye el árbol padre -> hijos a partir de parent_run_id y devuelve las raíces en orden."""
    for run in todos.values():
        run.child_runs = []
    raices = []
    for run in todos.values():
        padre = todos.get(run.parent_run_id) if run.parent_run_id else None
        (padre.child_runs if padre is not None else raices).append(run)
    return sorted(raices, key=lambda r: r.start_time)


def _salida_llm(outputs) -> str:
    try:
        g = outputs["generations"][0][0]
        texto = g.get("text") or (g.get("message", {}).get("kwargs", {}) or {}).get("content") or ""
        llamadas = (g.get("message", {}).get("kwargs", {}) or {}).get("tool_calls") or []
    except Exception:
        return _resumen(outputs, 90)
    if llamadas:
        return "tool_calls: " + ", ".join(f"{c.get('name')}({_resumen(c.get('args'), 60)})" for c in llamadas)
    return _resumen(texto, 90) if texto else "(sin texto: el agente usa su respaldo determinista)"


def ejecutar(escenario: str, salida: Path, enviar: bool | None = None) -> dict:
    """Corre el escenario y escribe el .log y el .json. Devuelve {log, json, runs, raices, urls}."""
    from autoland import chat
    from autoland.config import env
    from autoland.llm import get_llm
    from autoland.tools import crm

    crm.reset()
    clave = env("LANGSMITH_API_KEY")
    enviar = bool(clave) if enviar is None else enviar
    proyecto = env("LANGSMITH_PROJECT", "autoland") or "autoland"
    tid = f"traza-{uuid.uuid4().hex[:8]}"
    backend = env("LLM_BACKEND", "mock")
    turnos = []

    registro = Registro()
    callbacks = [registro]
    cliente = None
    if enviar:
        from langchain_core.tracers.langchain import LangChainTracer
        from langsmith import Client

        cliente = Client(anonymizer=_anonimizador())
        callbacks.append(LangChainTracer(project_name=proyecto, client=cliente, tags=["autoland", "traza-demo"]))
    cfg_original = chat._cfg
    chat._cfg = lambda t: {**cfg_original(t), "callbacks": callbacks}   # el grafo propaga los callbacks a cada nodo
    try:
        get_llm()  # carga el modelo antes de medir (en hf la carga tarda y no es parte de la ejecución)
        for texto in ESCENARIOS[escenario]:
            r = chat.responder(tid, texto)
            turnos.append({"cliente": texto, "desenlace": r.get("desenlace"),
                           "respuestas": [m["texto"] for m in r["mensajes"]]})
    finally:
        chat._cfg = cfg_original
    raices = [r for r in _arbol(registro.todos) if r.name == "autoland_chat"] or _arbol(registro.todos)

    urls = []
    if enviar and cliente is not None:
        from langchain_core.tracers.langchain import wait_for_all_tracers

        wait_for_all_tracers()
        cliente.flush()
        for raiz in raices:
            try:
                import warnings

                with warnings.catch_warnings():   # get_run_url sigue vigente en langsmith 0.14 (aviso de migración)
                    warnings.simplefilter("ignore")
                    urls.append(cliente.get_run_url(run=raiz, project_name=proyecto))
            except Exception as e:  # el envío no debe romper el reporte local
                urls.append(f"(no se obtuvo el enlace: {e})")

    salida.mkdir(parents=True, exist_ok=True)
    sello = datetime.now().strftime("%Y%m%d_%H%M%S")
    ruta_log, ruta_json = salida / f"traza_{sello}.log", salida / f"traza_{sello}.json"
    t0 = raices[0].start_time if raices else datetime.now(timezone.utc)
    filas, lineas, n = [], [], 0
    for i, raiz in enumerate(raices):
        lineas.append("")
        lineas.append(f"── Turno {i + 1} · cliente: «{_resumen(turnos[i]['cliente'] if i < len(turnos) else '', 110)}»")
        lineas.append(f"   trace_id={raiz.trace_id or raiz.id}" + (f" · {urls[i]}" if i < len(urls) else ""))
        for nivel, run in _recorrer(raiz):
            n += 1
            fin = run.end_time or run.start_time
            dur = (fin - run.start_time).total_seconds() * 1000
            desfase = (run.start_time - t0).total_seconds() * 1000
            pausa = bool(run.error) and "GraphInterrupt" in run.error
            estado = "PAUSA" if pausa else ("ERROR" if run.error else "ok")
            detalle = (_salida_llm(run.outputs) if run.run_type == "llm" else
                       _resumen(run.outputs, 90) if run.run_type in ("tool", "retriever") else "")
            if pausa:
                detalle = "interrupt: espera humana (HITL) o del cliente"
            lineas.append(f"{_ms(run.start_time)}  +{desfase:9.1f} ms  {dur:9.1f} ms  {run.run_type:<9} {estado:<5} "
                          f"{'  ' * nivel}{run.name}" + (f"  → {detalle}" if detalle else "")
                          + (f"  ✖ {_resumen(run.error, 120)}" if run.error and not pausa else ""))
            filas.append({"id": str(run.id), "trace_id": str(run.trace_id or raiz.id),
                          "parent_run_id": str(run.parent_run_id) if run.parent_run_id else None,
                          "nivel": nivel, "nombre": run.name, "tipo": run.run_type,
                          "inicio": run.start_time.isoformat(), "fin": fin.isoformat(), "duracion_ms": round(dur, 3),
                          "estado": estado, "error": _resumen(run.error, 500) if run.error else None,
                          "tags": list(run.tags or []), "entradas": _resumen(run.inputs, 300),
                          "salidas": _resumen(run.outputs, 300)})
    total = ((raices[-1].end_time or raices[-1].start_time) - t0).total_seconds() * 1000 if raices else 0
    por_tipo: dict[str, int] = {}
    for f in filas:
        por_tipo[f["tipo"]] = por_tipo.get(f["tipo"], 0) + 1
    cabecera = [
        "# Autoland · traza de ejecución (runs de LangChain / LangGraph, formato LangSmith)",
        f"# Fecha: {_ms(t0)} · escenario: {escenario} · thread_id: {tid} · LLM_BACKEND: {backend}",
        f"# LangSmith: {'enviado al proyecto «' + proyecto + '»' if enviar else 'solo local (sin LANGSMITH_API_KEY)'}",
        f"# Runs: {n} ({', '.join(f'{k}={v}' for k, v in sorted(por_tipo.items()))}) · duración total: {total:.1f} ms",
        "# Datos personales enmascarados ([DNI], [CELULAR], [EMAIL]).",
        "#",
        "# inicio (hora local, ms)    desfase         duración     tipo      estado  paso (sangría = anidamiento)",
    ]
    pie = ["", "── Resultado de la conversación"]
    for i, t in enumerate(turnos, 1):
        pie.append(f"   {i}. desenlace: {t['desenlace'] or '(en espera)'} · última respuesta: «{_resumen(t['respuestas'][-1] if t['respuestas'] else '', 160)}»")
    ruta_log.write_text("\n".join(cabecera + lineas + pie) + "\n", encoding="utf-8")
    ruta_json.write_text(json.dumps({"escenario": escenario, "thread_id": tid, "llm_backend": backend,
                                     "langsmith": {"enviado": enviar, "proyecto": proyecto, "urls": urls},
                                     "duracion_total_ms": round(total, 3), "turnos": [
                                         {**t, "cliente": _resumen(t["cliente"], 500),
                                          "respuestas": [_resumen(x, 500) for x in t["respuestas"]]} for t in turnos],
                                     "runs": filas}, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"log": ruta_log, "json": ruta_json, "runs": n, "raices": len(raices), "urls": urls, "por_tipo": por_tipo}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--escenario", choices=sorted(ESCENARIOS), default="multi")
    ap.add_argument("--salida", default=str(RAIZ / "reportes" / "langsmith"))
    ap.add_argument("--backend", default="mock", choices=["mock", "hf", "ollama", "endpoint"],
                    help="modelo de los agentes (mock = simulado, sin entrenamiento; hf/ollama = modelo entrenado)")
    ap.add_argument("--sin-envio", action="store_true", help="no enviar a LangSmith aunque haya LANGSMITH_API_KEY")
    a = ap.parse_args()
    _preparar_entorno(a.backend)
    r = ejecutar(a.escenario, Path(a.salida), enviar=False if a.sin_envio else None)
    print(f"Runs trazados: {r['runs']} en {r['raices']} turnos · {r['por_tipo']}")
    print(f"Log:  {r['log']}\nJSON: {r['json']}")
    for u in r["urls"]:
        print(f"LangSmith: {u}")


if __name__ == "__main__":
    main()
