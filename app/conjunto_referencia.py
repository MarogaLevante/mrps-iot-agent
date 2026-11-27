# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Conjunto de referencia del capítulo 7: veinte dispositivos para evaluar el agente.

Uso, desde la carpeta del proyecto y con el Python del entorno virtual:
    python -m app.conjunto_referencia

Da de alta los veinte modelos SIN lanzar el estudio de Claude, para que la evaluadora registre
primero su propia valoración (referencia ciega). Si un modelo ya existe, no se duplica.
"""
# init_db crea las tablas si no existen; upsert_device da de alta cada modelo sin duplicarlo.
from .db import init_db, upsert_device

# Los cinco primeros son los casos del capítulo 5; el resto, productos de distintos fabricantes,
# tipos y situaciones de soporte.
REFERENCE_SET = [
    ("Philips Hue", "Hue Bridge v1 (BSB001)", "smart-lighting"),
    ("Google Nest", "Nest Learning Thermostat 2.ª generación (Europa)", "thermostat"),
    ("Google Nest", "Dropcam Pro", "camera"),
    ("Google Nest", "Nest Secure (Nest Guard)", "alarm"),
    ("Insteon", "Hub 2 (2245-222)", "smart-home-hub"),
    ("Philips Hue", "Hue Bridge (2.ª generación)", "smart-lighting"),
    ("IKEA", "Dirigera", "smart-home-hub"),
    ("Shelly", "Plus 1", "smart-plug-relay"),
    ("Sonoff (ITEAD)", "Basic R2", "smart-plug-relay"),
    ("TP-Link", "Tapo P100", "smart-plug-relay"),
    ("TP-Link", "Kasa HS100", "smart-plug-relay"),
    ("Belkin", "Wemo Mini Smart Plug", "smart-plug-relay"),
    ("Amazon", "Echo Dot (3.ª generación)", "speaker"),
    ("Sonos", "Play:1", "speaker"),
    ("tado°", "Smart Thermostat V3+", "thermostat"),
    ("Arlo", "Pro 2", "camera"),
    ("Wyze", "Cam v2", "camera"),
    ("Aqara", "Hub M2", "smart-home-hub"),
    ("Wink", "Hub 2", "smart-home-hub"),
    ("Logitech", "Harmony Hub", "consumer-electronics"),
]


def register():
    """Registra los veinte modelos como dispositivos manuales y devuelve sus identificadores."""
    init_db()
    return [upsert_device({"source": "manual", "manufacturer": maker, "model": model,
                           "device_type": kind, "confidence": 1.0})
            for maker, model, kind in REFERENCE_SET]


if __name__ == "__main__":
    for device_id, (maker, model, _) in zip(register(), REFERENCE_SET):
        print(f"#{device_id}  {maker} {model}")
    print("Listo. No se ha lanzado ningún estudio de Claude.")
