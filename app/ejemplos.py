# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Ejemplos: los cinco casos retrospectivos del capítulo 5.

Al arrancar, la aplicación los carga ya evaluados con los niveles de su ficha, para que el panel
muestre resultados desde el primer momento, sin red y sin clave de Claude (se desactiva con
MRPS_EJEMPLOS=0). Su estudio no consulta a Claude, no admiten evidencias y no participan en la
evaluación de referencia. Los dispositivos reales de la red, o los añadidos a mano, se estudian
con el agente de forma normal.
"""
# json: guardar qué caso del capítulo 5 representa cada ejemplo.
import json
# date: convertir a fecha el fin de soporte de cada ficha.
from datetime import date

# latest_run y save_run: consultar y guardar el estudio de cada ejemplo.
from .agent_store import latest_run, save_run
# PROFILES y SOURCES: fichas y fuentes de los cinco casos del capítulo 5.
from .casos import PROFILES, SOURCES
# Funciones de la base de datos: dar de alta los ejemplos y consultarlos.
from .db import connection, get_device, upsert_device
# simulation_study: estudio de un caso a partir de su ficha, sin Claude.
from .device_study import simulation_study, study_identity
# save_support: guardar la fecha de fin de soporte de cada caso.
from .support import save_support


def load_examples():
    """Registra los cinco ejemplos si aún no existen y devuelve sus identificadores.

    Cada ejemplo se guarda ya estudiado con su ficha del capítulo 5 (sin Claude) y, si la ficha
    tiene fecha de fin de soporte, con esa fecha y su fuente, para que la tarjeta muestre sus
    colores y el estado del soporte desde el primer momento.
    """
    ids = []
    for key, profile in PROFILES.items():
        device_id = upsert_device({
            "ip": None,
            # El nombre de equipo identifica cada ejemplo y evita duplicarlo en cada arranque.
            "hostname": f"ejemplo-{key}",
            "manufacturer": profile.manufacturer,
            "model": profile.model,
            "device_type": profile.device_type,
            "source": "ejemplo",
            "confidence": 1.0,
            "raw_identity": json.dumps({"properties": {"simulated": "true", "perfil": key}}),
        })
        ids.append(device_id)
        if latest_run(device_id) is None:
            result = simulation_study(key)
            result["specs"]["_identity"] = study_identity(get_device(device_id))
            save_run(device_id, result)
        with connection() as conn:
            has_support = conn.execute("SELECT 1 FROM support_records WHERE device_id = ?",
                                       (device_id,)).fetchone()
        if profile.support_end and not has_support:
            save_support(device_id, date.fromisoformat(profile.support_end), SOURCES[f"{profile.case}1"])
    return ids
