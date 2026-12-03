"""A4 / A8 · Agente Conversacional: redacta los mensajes al cliente.

El LLM ajustado redacta el mensaje a partir del tipo y el contexto. Un guardián de hechos
verifica que el texto conserve los datos críticos (precios, códigos, entidad); si no, se usa
la plantilla. Los envíos pasan por mcp-mensajeria (reintentos + alerta).
"""
from __future__ import annotations

import json
import re

from autoland.llm import ask, prompts
from autoland.tools import mensajeria

PLANTILLAS: dict[str, str] = {
    "acuse": "¡Hola{saludo}! Recibimos tu {tramite} y ya la estamos procesando. En unos momentos te doy una respuesta.",
    "datos_faltantes": "Para continuar con tu {tramite} necesito que me indiques: {faltantes}.",
    "sin_stock": "Lo siento, por ahora no tenemos el {modelo} en ninguna sede ni un vehículo equivalente. Si deseas, te avisamos apenas ingrese una unidad.",
    "reservado_por_otro": "Lo siento, el {modelo} ({vin}) acaba de ser reservado por otro cliente. Si quieres, busco otra unidad para ti.",
    "propuesta_reserva": "{nota_alternativa}Tenemos el {vehiculo} en {sede}. Precio final: US$ {precio_final} (S/ {precio_final_pen}){nota_descuento}. Lo dejamos separado por {plazo_h} horas: responde «confirmo» para reservarlo o «no» para liberarlo.",
    "recordatorio": "Te recuerdo que el {vehiculo} sigue separado para ti; te quedan {horas_restantes} horas para confirmar la reserva.",
    "constancia_reserva": "¡Listo! Tu reserva {codigo} está confirmada: {vehiculo} en {sede}, precio final US$ {precio_final}. Te esperamos en la sede para completar la compra.",
    "reserva_cerrada": "Cerramos la reserva del {vehiculo} y liberamos la unidad. Si cambias de opinión, escríbenos y lo revisamos de nuevo.",
    "expediente_duplicado": "Ya tenemos un expediente de crédito con esos mismos datos ({codigo}, estado: {estado}), así que no es necesario enviarlo otra vez.",
    "vehiculo_no_disponible": "Lo siento, el {modelo} no está disponible en este momento, por lo que no podemos abrir el expediente de crédito. ¿Te ayudo a elegir otro modelo?",
    "documento_adicional": "{entidad} necesita tu {documento} para continuar con la evaluación. Puedes enviarlo por este mismo chat.",
    "credito_aprobado": "¡Buenas noticias! {entidad} aprobó tu crédito para el {modelo}: cuota de S/ {cuota} a {plazo_meses} meses. Un asesor te contactará para la firma.",
    "credito_rechazado": "Lamentamos informarte que {entidad} no aprobó el crédito para el {modelo} ({detalle}). Un asesor puede ayudarte a revisar otras opciones.",
}

# Datos que el texto final DEBE conservar (guardián de hechos)
HECHOS = {
    "propuesta_reserva": ["precio_final", "plazo_h"],
    "constancia_reserva": ["codigo", "precio_final"],
    "recordatorio": ["horas_restantes"],
    "expediente_duplicado": ["codigo"],
    "credito_aprobado": ["entidad", "cuota"],
    "credito_rechazado": ["entidad"],
    "documento_adicional": ["entidad"],
}


def _fmt(v):
    if isinstance(v, float) and not v.is_integer():
        return f"{v:,.2f}"
    if isinstance(v, (int, float)):
        return f"{int(v):,}"
    return v


def plantilla(tipo: str, ctx: dict) -> str:
    datos = {k: _fmt(v) for k, v in ctx.items()}
    datos.setdefault("saludo", f", {ctx['nombre'].split()[0]}" if ctx.get("nombre") else "")
    datos.setdefault("nota_alternativa", "")
    datos.setdefault("nota_descuento", "")
    datos.setdefault("tramite", "consulta")

    class _D(dict):
        def __missing__(self, k):
            return "—"

    return PLANTILLAS[tipo].format_map(_D(datos))


def _digits(s) -> str:
    return re.sub(r"\D", "", str(s))


def _parece_texto(texto: str) -> bool:
    """Descarta salidas degeneradas: casi todo letras/espacios/puntuación normal y sin restos de JSON."""
    if re.search(r"[{}\[\]<>|\\]", texto):
        return False
    normales = sum(c.isalnum() or c.isspace() or c in ".,;:¡!¿?()«»$/%-'\"" for c in texto)
    palabras = re.findall(r"[a-záéíóúñ]{3,}", texto.lower())
    return normales / len(texto) > 0.95 and len(palabras) >= 4


def _conserva(texto: str, tipo: str, ctx: dict) -> bool:
    for k in HECHOS.get(tipo, []):
        v = ctx.get(k)
        if v is None:
            continue
        if isinstance(v, (int, float)):
            if _digits(int(v)) not in _digits(texto):
                return False
        elif str(v).lower() not in texto.lower():
            return False
    return True


def prompt_mensaje(tipo: str, ctx: dict) -> str:
    """Formato de entrada del LLM (idéntico en generate_data.py)."""
    contexto = {k: v for k, v in ctx.items() if v not in (None, "")}
    return f"Tipo: {tipo}\nContexto: {json.dumps(contexto, ensure_ascii=False, default=str)}"


def redactar(tipo: str, ctx: dict) -> str:
    base = plantilla(tipo, ctx)
    texto = ask(prompts.MENSAJE, prompt_mensaje(tipo, ctx))
    if texto and 20 <= len(texto) <= 600 and _parece_texto(texto) and _conserva(texto, tipo, ctx):
        return texto
    return base


def enviar(tipo: str, ctx: dict, canal: str, destinatario: str, agente: str, alertar_a: str = "asesor") -> dict:
    """Redacta y envía; devuelve el mensaje para el chat."""
    texto = redactar(tipo, ctx)
    ok = mensajeria.enviar(canal, destinatario, texto, alertar_a=alertar_a, tipo=tipo)
    if not ok:
        texto += (f"\n\n(⚠️ No pudimos enviarte este mensaje por correo; se alertó al {alertar_a}. "
                  "Lo tienes aquí en el chat.)")
    return {"agente": agente, "texto": texto, "tipo": tipo}
