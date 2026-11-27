# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Modelo de cálculo del marco MRPS-IoT (apartado 4.4 de la memoria).

Cada dimensión es la media de sus criterios evaluables (0-4, y ×25 para la escala 0-100).
NE retira el criterio del cálculo. La puntuación global da el mismo peso a cada dimensión
evaluable y siempre se acompaña de la cobertura (criterios evaluados / 20). Los escenarios
A-E se calculan igual sobre sus propios subconjuntos de criterios.
"""
# mean: calcular la media de los criterios evaluables.
from statistics import mean

RUBRIC_VERSION = "anexo-a-v1"
DIMENSIONS = {
    "CF": ("Continuidad funcional", ("CF1", "CF2", "CF3", "CF4")),
    "IT": ("Independencia tecnológica", ("IT1", "IT2", "IT3", "IT4")),
    "CS": ("Continuidad de seguridad", ("CS1", "CS2", "CS3", "CS4")),
    "RM": ("Recuperabilidad y migración", ("RM1", "RM2", "RM3", "RM4")),
    "FV": ("Preparación para el fin de vida", ("FV1", "FV2", "FV3", "FV4")),
}
SCENARIOS = {
    "A": ("Pérdida de Internet", ("CF1", "CF4", "IT1", "CS3")),
    "B": ("Cierre de la nube del fabricante", ("CF2", "CF4", "IT1", "IT4", "RM4")),
    "C": ("Pérdida de la aplicación oficial", ("CF3", "IT1", "IT3", "RM2", "RM4")),
    "D": ("Fin de las actualizaciones", ("CS1", "CS3", "CS4", "RM3")),
    "E": ("Desaparición del fabricante", ("CF2", "CF3", "IT4", "RM2", "RM3", "RM4", "FV4")),
}
VALID_CODES = {code for _, codes in DIMENSIONS.values() for code in codes}


def score_group(name, criteria, scores):
    """Puntuación media (0-4 y 0-100) y cobertura de un grupo de criterios: una dimensión o un escenario."""
    values = [scores[code] for code in criteria if code in scores]
    average = mean(values) if values else None
    return average, {
        "name": name,
        "criteria": list(criteria),
        "score_0_4": round(average, 2) if average is not None else None,
        "score_100": round(average * 25, 1) if average is not None else None,
        "evaluated": len(values),
        "total": len(criteria),
        "evidence_coverage_percent": round(100 * len(values) / len(criteria), 1),
        "provisional": len(values) * 2 < len(criteria),
    }


def evaluate(rows):
    """Perfil completo de un dispositivo a partir de sus evidencias.

    Toma la última evidencia válida de cada criterio para la rúbrica vigente y calcula las
    dimensiones, la puntuación global, la cobertura y los escenarios A-E.
    """
    scores = {}
    for row in rows:
        if row.get("rubric_version", RUBRIC_VERSION) != RUBRIC_VERSION:
            continue
        code = row["criterion"].strip().upper()
        if code not in VALID_CODES:
            continue
        value = str(row["value"]).strip().upper()
        if value == "NE":
            scores.pop(code, None)
            continue
        try:
            number = float(value)
        except ValueError:
            continue
        if number in range(5):
            scores[code] = int(number)

    dimensions = {}
    averages = []
    for code, (name, criteria) in DIMENSIONS.items():
        average, dimensions[code] = score_group(name, criteria, scores)
        if average is not None:
            averages.append(average)

    overall = mean(averages) if averages else None
    score = overall * 25 if overall is not None else None
    provisional = len(scores) * 2 < len(VALID_CODES)
    label = "Sin evidencia suficiente"
    if score is not None and provisional:
        # Con menos del 50 % de criterios evaluados no se asigna una categoría.
        label = "Provisional (evidencia insuficiente)"
    elif score is not None:
        label = next(name for minimum, name in (
            (75, "Alta"), (50, "Media"), (25, "Baja"), (0, "Muy baja"),
        ) if score >= minimum)
    return {
        "rubric_version": RUBRIC_VERSION,
        "score_0_4": round(overall, 2) if overall is not None else None,
        "score_100": round(score, 1) if score is not None else None,
        "label": label,
        "evidence_coverage_percent": 100 * len(scores) / len(VALID_CODES),
        "provisional": provisional,
        "dimensions": dimensions,
        "scenarios": {
            code: score_group(name, criteria, scores)[1]
            for code, (name, criteria) in SCENARIOS.items()
        },
    }
