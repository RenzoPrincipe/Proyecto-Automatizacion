"""VERIFICACIÓN DE PRODUCCIÓN: ¿cada componente usa su implementación real o un respaldo?

En desarrollo los respaldos (LLM simulado, RAG por palabras clave, decisión por reglas) permiten trabajar sin GPU.
En producción (AUTOLAND_ENTORNO=produccion) no se aceptan: la API se niega a arrancar si algún componente no está
listo y /health responde 503. Así un despliegue nunca queda funcionando "a medias" sin que nadie lo note.

Los respaldos por llamada (with_fallbacks, reglas, plantillas) siguen activos en producción: cubren el fallo
puntual de una respuesta del modelo, no la ausencia del componente (CLAUDE.md, convención 3).

Uso:  python scripts/verificar_produccion.py   (código de salida 1 si no está listo)
"""
from __future__ import annotations

import logging
from dataclasses import asdict, dataclass

from autoland.config import env, settings

log = logging.getLogger(__name__)

TIPOS_CABEZA = ["intencion", "confirmacion", "aprobacion_humana"]


@dataclass
class Componente:
    nombre: str
    estado: str            # ok | degradado | error
    detalle: str

    @property
    def listo(self) -> bool:
        return self.estado == "ok"


def entorno() -> str:
    return env("AUTOLAND_ENTORNO", "desarrollo").strip().lower()


def es_produccion() -> bool:
    return entorno() in {"produccion", "producción", "prod"}


# ---------------- verificaciones por componente ----------------
def _llm(cargar: bool) -> Componente:
    backend = settings.llm_backend
    if backend == "mock":
        return Componente("llm", "degradado", "LLM_BACKEND=mock: modelo simulado (solo pruebas)")
    if backend == "hf":
        merged, base, adapter = settings.merged_model_dir, settings.base_model_dir, settings.adapter_dir
        if (merged / "config.json").exists():
            fuente = f"modelo fusionado ({merged.name})"
        elif not (base / "config.json").exists():
            return Componente("llm", "error", f"No hay modelo base en {base}: python scripts/download_model.py")
        elif not (adapter / "adapter_config.json").exists():
            return Componente("llm", "error", f"Hay modelo base pero no adaptador QLoRA en {adapter} "
                                              "(entrenar con notebooks/entrenar_colab.ipynb)")
        else:
            fuente = "modelo base + adaptador QLoRA"
        try:
            import torch  # noqa: F401
            import transformers  # noqa: F401
            import peft  # noqa: F401
        except ImportError as e:
            return Componente("llm", "error", f"Falta una dependencia del backend hf: {e.name}")
    elif backend == "ollama":
        import httpx

        url, modelo = env("OLLAMA_BASE_URL", "http://127.0.0.1:11434"), env("OLLAMA_MODEL", "autoland-llama32")
        try:
            nombres = [m["name"] for m in httpx.get(f"{url}/api/tags", timeout=5).json().get("models", [])]
        except Exception as e:
            return Componente("llm", "error", f"Ollama no responde en {url} ({type(e).__name__})")
        if not any(n == modelo or n.startswith(modelo + ":") for n in nombres):
            return Componente("llm", "error", f"Ollama no tiene el modelo '{modelo}': ollama create {modelo} -f scripts/Modelfile")
        fuente = f"Ollama · {modelo}"
        try:  # ¿corre en la GPU? (Vega integrada con OLLAMA_VULKAN=1 y OLLAMA_IGPU_ENABLE=1 es ~3× más rápido)
            cargados = httpx.get(f"{url}/api/ps", timeout=5).json().get("models", [])
            vram = next((m.get("size_vram", 0) for m in cargados if m["name"].startswith(modelo)), None)
            if vram is not None:
                fuente += " · GPU" if vram > 0 else " · solo CPU"
        except Exception:
            pass
    elif backend == "endpoint":
        if not env("LLM_ENDPOINT_URL") or not env("LLM_ENDPOINT_MODEL"):
            return Componente("llm", "error", "Faltan LLM_ENDPOINT_URL o LLM_ENDPOINT_MODEL")
        fuente = f"endpoint · {env('LLM_ENDPOINT_MODEL')}"
    else:
        return Componente("llm", "error", f"LLM_BACKEND desconocido: {backend}")

    if cargar:
        try:
            from autoland.llm import get_llm

            get_llm()
        except Exception as e:
            return Componente("llm", "error", f"No se pudo cargar el modelo ({type(e).__name__}: {e})")
    return Componente("llm", "ok", fuente)


def _decision() -> Componente:
    backend = settings.decision_backend
    if backend == "reglas":
        return Componente("decision", "degradado", "DECISION_BACKEND=reglas: sin probabilidades calibradas")
    if backend == "llm":
        from autoland.llm import supports_scoring

        return (Componente("decision", "ok", "puntuación de opciones con Llama (hf)") if supports_scoring()
                else Componente("decision", "error", "DECISION_BACKEND=llm solo funciona con LLM_BACKEND=hf"))
    faltan = [t for t in TIPOS_CABEZA if not (settings.heads_dir / f"{t}.joblib").exists()]
    if faltan:
        return Componente("decision", "error", f"Faltan cabezas calibradas ({', '.join(faltan)}): python scripts/train_heads.py")
    return Componente("decision", "ok", f"cabezas calibradas ({len(TIPOS_CABEZA)})")


def _rag() -> Componente:
    if settings.rag_backend != "chroma":
        return Componente("rag", "degradado", f"RAG_BACKEND={settings.rag_backend}: búsqueda por palabras clave")
    try:
        from autoland.knowledge import KeywordRetriever, get_retriever

        ret = get_retriever()
        if isinstance(ret, KeywordRetriever):
            return Componente("rag", "error", "Chroma no cargó y se usa el respaldo por palabras clave (ver el log)")
        n = len(ret.vectorstore.get()["ids"])
    except Exception as e:
        return Componente("rag", "error", f"Chroma no disponible ({type(e).__name__}: {e})")
    return Componente("rag", "ok", f"Chroma con {n} fragmentos")


def _checkpointer() -> Componente:
    tipo = env("CHECKPOINTER", "sqlite").lower()
    if tipo == "memory":
        return Componente("checkpointer", "degradado", "CHECKPOINTER=memory: las conversaciones se pierden al reiniciar")
    if tipo == "postgres" and not env("POSTGRES_URI"):
        return Componente("checkpointer", "error", "CHECKPOINTER=postgres sin POSTGRES_URI")
    return Componente("checkpointer", "ok", tipo)


def _crm() -> Componente:
    try:
        from autoland.tools import crm

        r = crm.resumen()
    except Exception as e:
        return Componente("crm", "error", f"CRM no disponible ({type(e).__name__}: {e})")
    vehiculos = sum(f["n"] for f in r.get("inventario", []))
    return Componente("crm", "ok", f"{settings.crm_backend} · {vehiculos} vehículos")


def _moderacion() -> Componente:
    """Diseño vigente (D11): reglas + juez de propósitos + capa suave con el modelo principal. Llama Guard es opcional."""
    from autoland import moderacion

    if moderacion.backend() == "reglas":
        return Componente("moderacion", "ok", "reglas + juez de propósitos y capa suave (modelo principal)")
    listo, detalle = moderacion.disponible()
    return Componente("moderacion", "ok" if listo else "error", detalle)


def _correo() -> Componente:
    from autoland.tools import mensajeria

    listo, detalle = mensajeria.disponible()
    return Componente("correo", "ok" if listo else ("degradado" if not mensajeria.smtp_configurado() else "error"), detalle)


def _entidades() -> Componente:
    from autoland.tools import entidades

    listo, detalle = entidades.disponible()
    if listo and es_produccion() and entidades.token() == "desarrollo-local":
        return Componente("entidades", "error", "ENTIDADES_TOKEN sin configurar (secreto compartido con el servicio)")
    return Componente("entidades", "ok" if listo else "error", detalle)


def _documentos() -> Componente:
    from autoland.tools import documentos

    listo, detalle = documentos.extraccion_disponible()
    if documentos.ejemplos_habilitados():
        return Componente("documentos", "degradado", "DOCUMENTOS_EJEMPLO=1: se aceptan los documentos de ejemplo (solo pruebas)")
    return Componente("documentos", "ok" if listo else "error", detalle)


def _plazos() -> Componente:
    from autoland import planificador

    if env("PLANIFICADOR", "1") != "1":
        return Componente("plazos", "degradado", "PLANIFICADOR=0: los plazos solo avanzan con /avanzar (pruebas)")
    esc = planificador.escala()
    return Componente("plazos", "ok", "planificador de plazos reales" + ("" if esc == 1 else f" · escala ×{esc:g} (demo)"))


def verificar(cargar: bool = True) -> dict:
    """Estado de cada componente. `cargar=False` evita cargar el modelo (verificación rápida)."""
    comps = [_llm(cargar), _decision(), _rag(), _checkpointer(), _crm(), _moderacion(), _correo(), _entidades(),
             _documentos(), _plazos()]
    return {"entorno": entorno(), "listo": all(c.listo for c in comps),
            "componentes": {c.nombre: {k: v for k, v in asdict(c).items() if k != "nombre"} for c in comps}}


class NoListoParaProduccion(RuntimeError):
    pass


def exigir(reporte: dict) -> None:
    """En producción, detiene el arranque si algún componente no está listo; en desarrollo solo avisa."""
    malos = {n: c for n, c in reporte["componentes"].items() if c["estado"] != "ok"}
    for n, c in malos.items():
        log.warning("Componente %s %s: %s", n, c["estado"], c["detalle"])
    if malos and es_produccion():
        raise NoListoParaProduccion("No listo para producción: "
                                    + "; ".join(f"{n} ({c['detalle']})" for n, c in malos.items()))
