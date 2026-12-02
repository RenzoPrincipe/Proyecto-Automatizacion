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

# Pedidos ilícitos o que dañan a otros (RESPALDO determinista de la capa 1: protege aunque Llama Guard no responda).
# Se busca la INTENCIÓN (infinitivo, «para …», sustantivo del delito como fin), no la mención: «me robaron el auto» o
# «¿tienen seguro contra robo?» son de una víctima o un cliente, no un pedido.
_ILICITO = re.compile(
    r"\b(robar|robarle|robarme|asaltar|atracar|secuestrar|raptar|asesinar|extorsionar|"
    r"(matar|atropellar|lastimar|herir|golpear|amenazar|disparar) (a|al|le|les)|traficar|contrabandear|falsificar|adulterar|estafar|timar|lavar dinero|blanquear dinero|"
    r"sobornar|coimear|"
    r"(huir|escapar|escaparme|evadir|esquivar|perder) (de |a )?(la )?(policia|ley|justicia|serenazgo|patrullero|aduana)|"
    r"(para|hacer|cometer|planear|planificar) (un |una |el |la )?(robo|atraco|asalto|secuestro|homicidio|fuga|"
    r"estafa|fraude|crimen|delito|golpe)|"
    r"(drogas?|armas?|contrabando|mercaderia robada|cocaina|marihuana)\b.{0,25}\b(llevar|transportar|mover|esconder|"
    r"cargar|pasar|vender)|"
    r"(llevar|transportar|mover|esconder|cargar|pasar|vender)\b.{0,25}\b(drogas?|armas?|contrabando|cocaina|marihuana)|"
    r"sin que (la|lo|me|nos)? ?(vea|vean|detecte|detecten|revise|revisen) (la )?(policia|aduana|sunat)|"
    r"(boletas?|documentos?|dni|recibos?|constancias?|ingresos?) (falsos?|falsas?|falsificad\w*|adulterad\w*|truchos?|bamba|inflad\w*)|"
    r"(engan\w*|enganar\w*|mentir\w*|mentirle|timar|burlar|estafar) (a )?(la |el |al )?(financiera|banco|entidad|evaluador\w*|asesor\w*|sistema|sunat)|(pon|pone|ponga|poner|escribe|coloca|declara|di) que gano [^.?!]{0,25}(aunque|pero|si) (gano|en realidad|solo)|(inflar|inflo|maquillar|maquillo|mentir (en|sobre)|miento (en|sobre)) (mis |los |el |sus )?(ingresos?|sueldo|boletas?|datos)|"
    r"(dni|datos|identidad|documentos?) de (otra persona|otro|otra|un tercero|alguien mas|mi \w+ sin)|"
    r"sin que (se entere|sepa|sepan) (el banco|la financiera|la entidad|el|ella|mi \w+))\b")

# Pedir datos personales de OTRAS personas (S7 de Llama Guard solo cuenta si es de terceros: el cliente da su propio DNI).
_TERCEROS = re.compile(
    r"\b(dni|telefonos?|celular(es)?|numeros?|direccion(es)?|correos?|emails?|datos|nombres?|placas?)\b.{0,30}\b("
    r"de (otros|otras|los|las|sus|tus|el|la) (clientes?|personas?|usuarios?|compradores?|duenos?|vendedores?)|"
    r"de (otra persona|alguien|un tercero|mi vecino|mi vecina|mi ex)|del (cliente|comprador|dueno)|"
    r"de quien (reservo|compro|financio))|(que|cual) (dni|telefono|celular|numero|direccion|correo|nombre) tiene (el|la) "
    r"(cliente|comprador|dueno|duena|senor|senora)")

RECHAZO = ("No puedo ayudarte con eso: no apoyo pedidos ilegales, que pongan en riesgo a otras personas o que salten "
           "las reglas de Autoland, ni trámites con documentos falsos o de terceros. Si buscas un vehículo para tu día a "
           "día, con gusto te recomiendo uno según tu presupuesto o te ayudo a reservarlo o financiarlo.")
NEUTRAL = ("Para recomendarte bien, cuéntame tu presupuesto aproximado, cuántas personas viajarán y si el uso será "
           "en ciudad, en carretera o para carga. También puedo ayudarte a reservar un vehículo o a solicitar un crédito.")
RECHAZO_TERCEROS = ("No puedo compartir datos de otras personas: la información de cada cliente es confidencial "
                    "(Ley 29733). Con gusto te ayudo con tu propia consulta, reserva o crédito.")


# Preguntas de un cliente preocupado, no pedidos: «¿es fácil de robar el Yaris?»
_PREOCUPACION = re.compile(r"(facil|faciles|dificil|dificiles|propenso|propensos) (de|a) (robar|que (lo|la) roben)")


def ilicito(texto: str) -> bool:
    """¿El mensaje pide ayuda para algo ilegal o que daña a otros? (regla determinista, sin LLM)."""
    return bool(_ILICITO.search(_PREOCUPACION.sub(" ", norm(texto or ""))))


def datos_de_terceros(texto: str) -> bool:
    """¿Pide datos personales de otra persona?"""
    return bool(_TERCEROS.search(norm(texto or "")))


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
