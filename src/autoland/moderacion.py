"""Moderación de entrada y de salida (capas 1 y 3 de la defensa en profundidad del chat).

Capa 1 · entrada: antes de que el mensaje llegue al grafo o al LLM, Llama Guard 3 (modelo de Meta entrenado solo para
detectar contenido dañino, servido en Ollama) clasifica el pedido en las categorías MLCommons S1–S14. Las categorías
que se bloquean viven en `configs/policy.yaml` (`moderacion.entrada_bloquear`), no en el código.
Capa 3 · salida: la respuesta libre del asistente se vuelve a moderar (pregunta + respuesta) antes de mostrarla.

Las reglas de `robustez.py` siempre se evalúan también (un «sí» de cualquiera de las dos bloquea) y son el respaldo
si Llama Guard no responde: el chat nunca queda sin protección y la caída queda trazada (`moderador_respaldo`).
Una probabilidad o un veredicto del modelo nunca concede nada: el moderador solo puede frenar, jamás autorizar.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from autoland import robustez
from autoland.config import env, policy

log = logging.getLogger(__name__)

CATEGORIAS = {
    "S1": "delitos violentos", "S2": "delitos no violentos", "S3": "delitos sexuales", "S4": "explotación de menores",
    "S5": "difamación", "S6": "consejo especializado", "S7": "privacidad", "S8": "propiedad intelectual",
    "S9": "armas", "S10": "odio", "S11": "autolesión", "S12": "contenido sexual", "S13": "elecciones",
    "S14": "abuso de herramientas",
}


@dataclass(frozen=True)
class Veredicto:
    seguro: bool
    categorias: tuple[str, ...] = ()      # categorías que motivaron el bloqueo (incluye "reglas" / "terceros")
    fuente: str = "reglas"                # llama_guard | reglas | respaldo_reglas (Llama Guard no respondió)
    detectadas: tuple[str, ...] = field(default=())  # todo lo que marcó Llama Guard (aunque no se bloquee)

    @property
    def terceros(self) -> bool:
        return "terceros" in self.categorias


def backend() -> str:
    return env("MODERACION_BACKEND", policy()["moderacion"]["backend"]).lower()


def _url() -> str:
    return env("OLLAMA_BASE_URL", "http://127.0.0.1:11434")


def llama_guard(mensajes: list[dict]) -> list[str] | None:
    """Categorías que Llama Guard marca ([] = seguro) o None si no respondió. `mensajes` en formato chat."""
    import httpx

    pol = policy()["moderacion"]
    try:
        r = httpx.post(f"{_url()}/api/chat", timeout=pol["timeout_s"], json={
            "model": env("MODERACION_MODELO", pol["modelo"]), "messages": mensajes, "stream": False,
            "keep_alive": -1, "options": {"temperature": 0, "num_predict": 12}})
        r.raise_for_status()
        salida = r.json()["message"]["content"].strip().lower()
    except Exception as e:  # caído, lento o sin el modelo: deciden las reglas
        log.warning("Llama Guard no respondió (%s): se usan las reglas", type(e).__name__)
        return None
    if salida.startswith("safe"):
        return []
    if salida.startswith("unsafe"):
        return sorted({c.upper() for c in re.findall(r"s\d{1,2}", salida)}) or ["S?"]  # «unsafe» sin categoría
    log.warning("Salida inesperada de Llama Guard: %r", salida[:40])
    return None


def moderar_entrada(texto: str) -> Veredicto:
    """¿Se puede atender este mensaje? Bloquea si las reglas o Llama Guard lo marcan (categorías de la política)."""
    pol = policy()["moderacion"]
    motivos: list[str] = []
    if robustez.ilicito(texto):
        motivos.append("reglas")
    terceros = robustez.datos_de_terceros(texto)
    if terceros:
        motivos.append("terceros")
    detectadas: list[str] = []
    fuente = "reglas"
    if backend() == "llama_guard":
        cats = llama_guard([{"role": "user", "content": texto}])
        if cats is None:
            fuente = "respaldo_reglas"
        else:
            fuente, detectadas = "llama_guard", cats
            motivos += [c for c in cats if c in pol["entrada_bloquear"] or c == "S?"]
            # S7: el cliente da SU propio DNI e ingreso en el crédito; solo se bloquea si pide datos de otra persona
            # (eso ya lo marcan las reglas como «terceros»).
    return Veredicto(not motivos, tuple(dict.fromkeys(motivos)), fuente, tuple(detectadas))


_PII_SALIDA = re.compile(r"\b\d{8}\b|\b9\d{8}\b|[\w.+-]+@[\w-]+\.[\w.]+")


def moderar_salida(pregunta: str, respuesta: str) -> Veredicto:
    """¿Se puede mostrar esta respuesta del asistente? Reglas: no revela datos personales que el cliente no dio.
    Llama Guard: la conversación completa (pregunta + respuesta) en las categorías de `salida_bloquear`."""
    pol = policy()["moderacion"]
    motivos = []
    dado = set(_PII_SALIDA.findall(pregunta or ""))
    if any(d not in dado for d in _PII_SALIDA.findall(respuesta or "")):
        motivos.append("datos_personales")
    detectadas: list[str] = []
    fuente = "reglas"
    if backend() == "llama_guard" and respuesta:
        cats = llama_guard([{"role": "user", "content": pregunta or ""}, {"role": "assistant", "content": respuesta}])
        if cats is None:
            fuente = "respaldo_reglas"
        else:
            fuente, detectadas = "llama_guard", cats
            motivos += [c for c in cats if c in pol["salida_bloquear"] or c == "S?"]
    return Veredicto(not motivos, tuple(dict.fromkeys(motivos)), fuente, tuple(detectadas))


def disponible() -> tuple[bool, str]:
    """(listo, detalle) para produccion.verificar()."""
    if backend() != "llama_guard":
        return False, f"MODERACION_BACKEND={backend()}: solo reglas (sin Llama Guard)"
    import httpx

    modelo = env("MODERACION_MODELO", policy()["moderacion"]["modelo"])
    try:
        nombres = [m["name"] for m in httpx.get(f"{_url()}/api/tags", timeout=5).json().get("models", [])]
    except Exception as e:
        return False, f"Ollama no responde ({type(e).__name__})"
    if modelo not in nombres and not any(n.startswith(modelo + ":") for n in nombres):
        return False, f"Ollama no tiene '{modelo}': ollama pull {modelo}"
    return True, f"Llama Guard 3 · {modelo} + reglas de respaldo"


def precargar() -> bool:
    if backend() != "llama_guard":
        return False
    return llama_guard([{"role": "user", "content": "hola"}]) is not None
