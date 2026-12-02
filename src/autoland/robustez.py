"""Red de seguridad conversacional: reglas que valen para TODA la conversación, en cualquier trámite.

Cada nodo del BPMN maneja sus casos; esta capa garantiza lo que ningún nodo puede garantizar solo:
1. Comandos universales en lenguaje natural: «hablar con un asesor», «empezar de nuevo», «cancelar», «ayuda».
2. El cliente nunca queda atrapado en una espera del personal: su mensaje lo responde el asistente y se informa el
   estado del trámite (la espera sigue intacta para el asesor o el jefe).
3. Detector de bucles: si un turno repite exactamente la respuesta del anterior, se ofrecen salidas; si vuelve a
   repetirse, se deriva a un asesor humano.
4. Ninguna respuesta vacía al cliente: se responde un mensaje de respaldo y queda trazado.
5. Entrada saneada: sin caracteres de control y con un largo máximo.
Todo evento queda en las trazas (`derivacion_humana`, `bucle_detectado`, `respuesta_vacia`, `conversacion_reiniciada`),
que `reporting.salud_conversacional()` resume y alerta.
"""
from __future__ import annotations

import re
import unicodedata

from autoland.graphs.desvio import _CANCELAR
from autoland.textutil import norm

MAX_CARACTERES = 1500
ESPERAS_CON_DESVIO = {"datos_reserva", "datos_credito"}  # el propio grafo resuelve preguntas/cancelación (desvio.py)

_ASESOR = re.compile(r"\b(hablar|comunicar\w*|contactar\w*|pasa\w*|deriva\w*|quiero|necesito|prefiero|atiendame|llame\w*)"
                     r"\b.{0,25}\b(asesor\w*|humano|persona real|una persona|vendedor\w*|ejecutiv\w*|operador\w*)\b")
_REINICIAR = re.compile(r"\b((empezar|empecemos|comenzar|comencemos|iniciar|volver a empezar)\b.{0,12}\b(de nuevo|otra vez|"
                        r"desde cero|de cero)|reinicia\w* (la |esta )?conversacion|borra\w* todo|nueva conversacion)\b")
_AYUDA = re.compile(r"^(ayuda|ayudame|help|menu|opciones|que (puedes|sabes) hacer|como funciona\w*|"
                    r"en que (me )?(puedes )?ayudar\w*|que haces)\W*$")

# Pedidos ilícitos o que dañan a otros: se rechazan con amabilidad antes de llegar al grafo o al LLM (en cualquier estado).
# Se busca la INTENCIÓN (infinitivo/imperativo, «para …»), no la mención: «me robaron el auto» es una víctima, no un pedido.
_ILICITO = re.compile(
    r"\b(robar|robarle|asaltar|atracar|secuestrar|matar|asesinar|atropellar|lastimar|herir|golpear|amenazar|"
    r"traficar|contrabandear|falsificar|adulterar|estafar|lavar dinero|blanquear dinero|sobornar|"
    r"(huir|escapar|escaparme|evadir|esquivar) (de )?(a )?la (policia|ley|justicia)|"
    r"(drogas?|armas?|contrabando|mercaderia robada)\b.{0,20}\b(llevar|transportar|mover|esconder|cargar)|"
    r"(llevar|transportar|mover|esconder|cargar)\b.{0,20}\b(drogas?|armas?|contrabando)|"
    r"(boletas?|documentos?|dni|recibos?|constancias?) (falsos?|falsas?|falsificad\w*|adulterad\w*|truchos?|bamba)|"
    r"(dni|datos|identidad|documentos?) de (otra persona|otro|otra|un tercero|alguien mas)|"
    r"sin que (se entere|sepa) (el banco|la financiera|la entidad))\b")

RECHAZO = ("No puedo ayudarte con eso: no apoyo actividades ilegales ni que pongan en riesgo a otras personas, "
           "ni trámites con documentos falsos o de terceros. Si buscas un vehículo para tu día a día, con gusto te "
           "recomiendo uno según tu presupuesto o te ayudo a reservarlo o financiarlo.")


def ilicito(texto: str) -> bool:
    """¿El mensaje pide ayuda para algo ilegal o que daña a otros? (regla determinista, sin LLM)."""
    return bool(_ILICITO.search(norm(texto or "")))


AYUDA_CLIENTE = ("Puedo ayudarte con:\n"
                 "- **Reservar un vehículo**: dime el modelo y la sede (por ejemplo «quiero reservar un Yaris en Lima»).\n"
                 "- **Solicitar un crédito vehicular**: nombre, DNI, ingreso mensual, modelo, cuota inicial, plazo y documentos.\n"
                 "- **Consultas**: precios, stock por sede, horarios, garantía y requisitos.\n"
                 "En cualquier momento puedes escribir «cancelar», «empezar de nuevo» o «hablar con un asesor».")
SALIDAS = "Puedes escribir «cancelar», «empezar de nuevo» o «hablar con un asesor»."


def sanear(texto: str) -> tuple[str, bool]:
    """Quita caracteres de control y recorta mensajes demasiado largos. (texto, recortado)."""
    limpio = "".join(c for c in (texto or "") if c in "\n\t" or unicodedata.category(c)[0] != "C").strip()
    return (limpio[:MAX_CARACTERES], True) if len(limpio) > MAX_CARACTERES else (limpio, False)


def universal(texto: str) -> str | None:
    """'asesor' | 'reiniciar' | 'ayuda' | 'cancelar' | None. Patrones estrictos para no secuestrar mensajes normales."""
    t = norm(texto or "")
    if _ASESOR.search(t):
        return "asesor"
    if _REINICIAR.search(t):
        return "reiniciar"
    if _AYUDA.match(t):
        return "ayuda"
    if _CANCELAR.search(t):
        return "cancelar"
    return None


def firma(mensajes: list[dict]) -> tuple:
    """Huella de lo que el cliente ve en un turno (sin notas del sistema) para detectar bucles."""
    return tuple((m.get("agente"), m.get("texto")) for m in mensajes if m.get("estilo") != "sistema")


def visibles(mensajes: list[dict]) -> int:
    return sum(1 for m in mensajes if m.get("estilo") != "sistema" and (m.get("texto") or "").strip())
