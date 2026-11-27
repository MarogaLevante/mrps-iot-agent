# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Estudio de los casos del capítulo 5 que la aplicación muestra como ejemplos.

Su estudio no consulta a Claude: muestra las funciones y los niveles de su ficha del capítulo 5.
Esas propuestas nunca pueden aceptarse como evidencia, porque describen la situación anterior
al cese y no el producto actual.
"""
# json: leer los datos que anunció cada dispositivo, guardados como texto.
import json

# PROFILES y SOURCES: fichas y fuentes de los cinco casos del capítulo 5.
from .casos import PROFILES, SOURCES

# validate_assessment: genera las veinte propuestas con el mismo formato que las del agente.
from .llm.validation import validate_assessment
# RUBRIC_VERSION: versión de la rúbrica de los niveles de las fichas.
from .scoring import RUBRIC_VERSION


def announced(device):
    """Propiedades del anuncio mDNS guardadas al descubrir el dispositivo."""
    try:
        properties = json.loads(device.get("raw_identity") or "{}").get("properties", {})
    except (ValueError, AttributeError):
        return {}
    return properties if isinstance(properties, dict) else {}


def is_simulated(device):
    """True si el equipo es uno de los casos del capítulo 5 cargados como ejemplo."""
    return announced(device).get("simulated") == "true"


def simulation_key(device):
    """Caso del capítulo 5 del equipo, solo si su fabricante y su modelo coinciden con la ficha."""
    if not is_simulated(device):
        return None
    key = announced(device).get("perfil")
    profile = PROFILES.get(key)
    if profile and (device.get("manufacturer"), device.get("model")) == (profile.manufacturer, profile.model):
        return key
    return None


def study_identity(device):
    """Identidad con la que se guarda un estudio. Si cambia, el estudio guardado deja de reutilizarse."""
    key = simulation_key(device)
    return [device.get("manufacturer"), device.get("model"), key, device.get("source"),
            [PROFILES[key].case, len(PROFILES[key].levels)] if key else None]


def simulation_rows(device):
    """Niveles de la ficha del capítulo 5 de un caso cargado como ejemplo, con el formato de las evidencias.

    Solo se usan para mostrar la puntuación del ejemplo (Tablas 14 y 15 de la
    memoria). No se guardan como evidencia ni cuentan en ninguna evaluación real.
    """
    key = simulation_key(device)
    if key is None:
        return []
    return [{"criterion": code, "value": str(level.value), "rubric_version": RUBRIC_VERSION,
             "source_type": "ficha-capitulo-5", "source_ref": SOURCES[level.source]}
            for code, level in PROFILES[key].levels.items()]


def simulation_study(key):
    """Estudio de un caso del capítulo 5: funciones y niveles de su ficha del capítulo 5, sin consultar a Claude."""
    profile = PROFILES[key]
    lab = f"Ficha del caso {profile.case} del capítulo 5 (app/casos.py)"
    functions = [{
        "nombre": f.name, "tipo": f.kind, "sin_internet": "no" if f.requires_cloud else "si",
        "fuente": SOURCES[f.source],
    } for f in profile.functions]
    proposals, _ = validate_assessment({}, [])
    for proposal in proposals:
        level = profile.levels.get(proposal["criterion"])
        if level is None:
            proposal["justification"] = "Sin evidencia anterior al cese en la ficha del capítulo 5."
            continue
        proposal.update(value=level.value, proposed_value=level.value, justification=level.justification,
                        source_url=SOURCES[level.source], excerpt=None, verified=True, confidence=1,
                        note=f"Fuente {level.source} de la Tabla 12. {lab}.")
    specs = {"funciones": functions, "fin_soporte": profile.support_end, "cese": profile.cessation,
             "caso": profile.case}
    return {"model": "ficha-capitulo-5", "specs": specs, "proposals": proposals,
            "identified_as": f"{profile.manufacturer} {profile.model} (caso del capítulo 5)"}
