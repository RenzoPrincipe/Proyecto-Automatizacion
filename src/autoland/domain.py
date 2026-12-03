"""Catálogo de dominio de Autoland (datos ficticios, compartidos por la semilla y el generador de datos)."""

SEDES = ["Trujillo", "Chiclayo", "Piura", "Lima"]  # Autoland Norte: las del entrenamiento del modelo (prompts fijos)


def sedes() -> list[str]:
    """Sedes de la concesionaria actual (configs/tenants/<id>.yaml)."""
    from autoland import tenant

    return tenant.sedes() or list(SEDES)

# modelo, marca, segmento, precio lista nuevo (USD)
MODELOS = [
    ("Yaris", "Toyota", "sedan", 18900),
    ("Corolla", "Toyota", "sedan", 26500),
    ("RAV4", "Toyota", "suv", 38900),
    ("Hilux", "Toyota", "pickup", 41500),
    ("Accent", "Hyundai", "sedan", 17500),
    ("Elantra", "Hyundai", "sedan", 24900),
    ("Tucson", "Hyundai", "suv", 33900),
    ("Creta", "Hyundai", "suv", 25900),
    ("Rio", "Kia", "sedan", 17200),
    ("Sportage", "Kia", "suv", 32500),
    ("Seltos", "Kia", "suv", 26900),
    ("Versa", "Nissan", "sedan", 18500),
    ("Kicks", "Nissan", "suv", 23900),
    ("Frontier", "Nissan", "pickup", 39900),
    ("Swift", "Suzuki", "hatchback", 15900),
    ("Vitara", "Suzuki", "suv", 24500),
    ("CX-30", "Mazda", "suv", 31900),
    ("Mazda 3", "Mazda", "sedan", 27900),
]

CONDICIONES = {"nuevo": 1.0, "seminuevo": 0.78}

ENTIDADES = [
    # nombre, ingreso_min (S/), ratio_cuota_max, tasa_anual %, plazo_max, monto_max (S/), responde
    ("Banco Andino", 3500, 0.35, 11.9, 72, 250000, True),
    ("Financiera Norte", 2200, 0.40, 15.5, 60, 150000, True),
    ("Caja Moche", 1800, 0.40, 17.9, 48, 90000, True),
    ("Crédito Pacífico", 2800, 0.38, 15.9, 60, 180000, False),  # entidad lenta: sirve para el temporizador de 10 días
]

TIPO_CAMBIO = 3.75  # S/ por USD (fijo, ficticio)


def modelo_info(nombre: str):
    for m in MODELOS:
        if m[0].lower() == nombre.lower():
            return {"modelo": m[0], "marca": m[1], "segmento": m[2], "precio_usd": m[3]}
    return None


def nombres_modelos() -> list[str]:
    return [m[0] for m in MODELOS]
