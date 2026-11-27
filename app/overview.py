# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Vista rápida de un dispositivo: estado del soporte y dimensiones afectadas.

Resume en lenguaje sencillo lo que el panel detallado muestra criterio a criterio. Cada nivel
procede de una evidencia aceptada o, si no la hay, de la propuesta pendiente del último
estudio; en ese caso la dimensión se marca como provisional. Los umbrales son los de la
Tabla 8 de la memoria: menos de 50 sobre 100 es una dimensión afectada; de 50 a 74, una
dimensión afectada en parte.
"""
# date: calcular el estado del soporte con la fecha de hoy.
from datetime import date
# mean: media de los criterios de cada dimensión.
from statistics import mean

# latest_run: último estudio del dispositivo, para mostrar sus propuestas como provisionales.
from .agent_store import latest_run
# Funciones de la base de datos: dispositivo y evidencias.
from .db import connection, get_device, list_evidence
# is_simulated: saber si el dispositivo es un caso del capítulo 5.
from .device_study import is_simulated
# CRITERIA: nombre y niveles de cada criterio, para explicarlos en la ficha.
from .framework import CRITERIA
# DIMENSIONS: las cinco dimensiones; RUBRIC_VERSION: rúbrica vigente.
from .scoring import DIMENSIONS, RUBRIC_VERSION
# support_status: estado del soporte (vigente, próximo, finalizado o desconocido).
from .support import support_status

MEANING = {
    "CF": "Puede dejar de funcionar, o perder funciones importantes, sin Internet, sin la nube o sin la aplicación del fabricante.",
    "IT": "Depende del fabricante para controlarlo: hay poco o ningún control local, protocolos abiertos o interfaces documentadas.",
    "CS": "Puede quedarse sin actualizaciones de seguridad o con vulnerabilidades sin corregir.",
    "RM": "Será difícil recuperarlo o llevarlo a otra plataforma si el fabricante desaparece.",
    "FV": "El fabricante no informa ni prepara bien qué ocurrirá cuando termine el soporte.",
}


def _levels(device_id):
    """Nivel vigente de cada criterio y su origen (evidencia aceptada o propuesta pendiente)."""
    levels = {}
    for row in list_evidence(device_id):
        if row.get("rubric_version") != RUBRIC_VERSION or row["criterion"] not in CRITERIA:
            continue
        if row["value"] == "NE":
            levels.pop(row["criterion"], None)
        else:
            levels[row["criterion"]] = (int(row["value"]), "evidencia")
    run = latest_run(device_id)
    for proposal in (run or {}).get("proposals", []):
        code = proposal["criterion"]
        if (code not in levels and code in CRITERIA and proposal["value"] != "NE"
                and proposal["status"] != "rejected"):
            levels[code] = (int(proposal["value"]), "propuesta")
    return levels, run


def _status(score):
    """Estado de una dimensión según la Tabla 8: afectada (<50), en parte (50-74), bien (≥75) o sin datos."""
    if score is None:
        return "sin_datos"
    return "afectada" if score < 50 else "parcial" if score < 75 else "bien"


def device_overview(device_id):
    """Datos de la vista rápida: estado del soporte y de las cinco dimensiones, con los criterios que fallan."""
    device = get_device(device_id)
    if device is None:
        return None
    levels, run = _levels(device_id)
    dimensions = []
    for code, (name, criteria) in DIMENSIONS.items():
        known = {c: levels[c] for c in criteria if c in levels}
        score = round(mean(v for v, _ in known.values()) * 25, 1) if known else None
        dimensions.append({
            "code": code, "name": name, "status": _status(score), "score_100": score,
            "evaluated": len(known), "total": len(criteria),
            "provisional": any(origin == "propuesta" for _, origin in known.values()),
            "meaning": MEANING[code],
            "weak": [{"code": c, "name": CRITERIA[c]["name"], "value": v,
                      "level": CRITERIA[c]["levels"][v], "origin": origin}
                     for c, (v, origin) in known.items() if v <= 2],
        })
    with connection() as conn:
        record = conn.execute("SELECT end_date, source_ref FROM support_records WHERE device_id = ?",
                              (device_id,)).fetchone()
    support = {"status": "sin_registro", "end_date": None, "source_ref": None}
    if record:
        support = {"status": support_status(record["end_date"], date.today()),
                   "end_date": record["end_date"], "source_ref": record["source_ref"]}
    counts = {status: sum(d["status"] == status for d in dimensions)
              for status in ("afectada", "parcial", "bien", "sin_datos")}
    return {
        "id": device_id, "manufacturer": device["manufacturer"], "model": device["model"],
        "device_type": device["device_type"], "ip": device["ip"], "source": device["source"],
        "simulated": is_simulated(device), "support": support, "dimensions": dimensions,
        "counts": counts, "studied": run is not None,
        "study_model": (run or {}).get("model"),
    }
