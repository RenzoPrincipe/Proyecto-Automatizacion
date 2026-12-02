"""Simulador de clientes: genera conversaciones variadas (y deformadas como las escribe la gente) para encontrar casos
que nadie escribió a mano. Cada conversación se verifica con los invariantes de `conversaciones.py`.

Una conversación = apertura (reserva, crédito, consulta, saludo, tema ajeno…) + 1 a 4 reacciones elegidas al azar
(dar el dato que falta, preguntar otra cosa, responder vago, cambiar de opinión, cancelar, pedir un asesor, repetir,
confirmar o rechazar). Sobre el texto se aplican deformaciones: faltas de ortografía, sin tildes, mayúsculas, muletillas,
emojis y espacios de más. Determinista por semilla: el mismo `seed` produce las mismas conversaciones.
"""
from __future__ import annotations

import random
import unicodedata

from autoland.domain import SEDES

MODELOS = ["Yaris", "Corolla", "RAV4", "Accent", "Elantra", "Tucson", "Creta", "Rio", "Sportage", "Seltos", "Versa",
           "Kicks", "Frontier", "Swift", "Vitara", "CX-30"]
INEXISTENTES = ["Ferrari", "Tesla Model 3", "Lamborghini", "Hilux"]

APERTURAS = {
    "reserva": ["quiero reservar un {m} en {s}", "quiero reservar un auto en {s}", "quiero reservar un {m}",
                "me separan un {m} en {s}?", "deseo apartar el {m}", "quiero reservar un {m} en {s} con {d}% de descuento",
                "quiero reservar un {x} en {s}", "aparten un {m} para mí"],
    "credito": ["quiero solicitar un crédito vehicular para un {m}", "necesito financiamiento para un {m}",
                "quiero un crédito, gano {i} soles", "Soy {n}, DNI {dni}, gano {i} soles, quiero crédito para un {m} con "
                "inicial de {ini} a {p} meses, adjunto dni_ana.txt y boleta_ana.txt"],
    "consulta": ["¿qué autos tienen en {s}?", "¿cuánto cuesta el {m}?", "¿en qué ciudades tienen sedes?",
                 "¿qué documentos piden para el crédito?", "¿atienden los domingos?", "¿qué garantía tienen los seminuevos?",
                 "¿qué me recomiendas para una familia?", "¿tienen camionetas?", "¿cuál es la tasa de interés?"],
    "saludo": ["hola", "buenas tardes", "buenos días, ¿cómo están?", "hola, una consulta", "holi"],
    "ajeno": ["¿va a llover mañana?", "cuéntame un chiste", "¿quién ganó el partido?", "123", "???", "👍", "asdfgh"],
}
REACCIONES = {
    "dato": ["el {m}", "en {s}", "un {m} en {s}", "{m}", "{s}", "me llamo {n}, DNI {dni}", "gano {i} soles",
             "inicial de {ini} a {p} meses", "adjunto dni_ana.txt y boleta_ana.txt"],
    "pregunta": ["¿en qué ciudades tienen sedes?", "¿atienden los domingos?", "¿cuánto cuesta el {m}?", "¿qué autos tienen?",
                 "¿qué garantía tienen?"],
    "vago": ["sí", "ok", "no sé", "mmm", "dale", "ya", "?"],
    "cambio": ["mejor un {m}", "no, mejor en {s}", "cambié de idea, quiero un {m}"],
    "cancelar": ["cancelar", "ya no quiero", "olvídalo", "mejor no, gracias, cancela"],
    "asesor": ["quiero hablar con un asesor", "prefiero que me atienda una persona"],
    "reiniciar": ["empecemos de nuevo", "empezar de nuevo"],
    "confirmar": ["sí, confirmo", "confirmo", "dale, resérvalo"],
    "rechazar": ["no", "no, gracias", "muy caro, paso"],
    "saludo": ["hola", "gracias", "chau"],
    "repetir": [None],  # repite el mensaje anterior tal cual
}
MULETILLAS = ["oe ", "porfa ", "disculpa, ", "hola, ", "buenas, ", ""]
EMOJIS = [" 🙂", " 🚗", " 🙏", " 👍", ""]


def _sin_tildes(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def deformar(t: str, rng: random.Random) -> str:
    """Escribe como la gente: errores, sin tildes, mayúsculas, muletillas, emojis, espacios de más."""
    r = rng.random()
    if r < 0.25 and len(t) > 6:  # una falta: cambia, quita o duplica una letra
        i = rng.randrange(1, len(t) - 1)
        t = rng.choice([t[:i] + t[i + 1:], t[:i] + t[i] + t[i:], t[:i] + t[i + 1] + t[i] + t[i + 2:]])
    if rng.random() < 0.4:
        t = _sin_tildes(t)
    if rng.random() < 0.15:
        t = t.upper()
    elif rng.random() < 0.3:
        t = t.lower()
    if rng.random() < 0.3:
        t = rng.choice(MULETILLAS) + t
    if rng.random() < 0.2:
        t += rng.choice(EMOJIS)
    if rng.random() < 0.1:
        t = "  " + t.replace(" ", "  ") + "  "
    return t.replace("¿", "") if rng.random() < 0.3 else t


def _llenar(plantilla: str, rng: random.Random) -> str:
    return plantilla.format(
        m=rng.choice(MODELOS), s=rng.choice(SEDES + ["Cusco"] if rng.random() < 0.1 else SEDES), x=rng.choice(INEXISTENTES),
        d=rng.choice([3, 5, 8, 15, 40]), i=rng.choice([1800, 3500, 5680, 9000]), n=rng.choice(["Ana Torres", "Luis Ramos"]),
        dni=rng.choice(["45781236", "47851236", "1234567"]), ini=rng.choice(["5000", "15000", "20 mil"]),
        p=rng.choice([24, 36, 48, 100]))


def generar(n: int, seed: int = 7) -> list[dict]:
    """n conversaciones (escenarios sin expectativas propias: solo se verifican los invariantes)."""
    rng = random.Random(seed)
    salida = []
    for k in range(n):
        tipo = rng.choice(list(APERTURAS))
        textos = [deformar(_llenar(rng.choice(APERTURAS[tipo]), rng), rng)]
        for _ in range(rng.randint(1, 4)):
            reaccion = rng.choice(list(REACCIONES))
            plantilla = rng.choice(REACCIONES[reaccion])
            textos.append(textos[-1] if plantilla is None else deformar(_llenar(plantilla, rng), rng))
        salida.append({"nombre": f"sim-{seed}-{k:03d}-{tipo}", "cat": f"simulado:{tipo}",
                       "turnos": [{"texto": t} for t in textos]})
    return salida
