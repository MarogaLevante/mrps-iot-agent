# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Catálogo de los veinte criterios del marco MRPS-IoT (Anexo A de la memoria).

Los criterios, sus cinco niveles y las evidencias admisibles se leen de criteria.tsv,
de modo que la rúbrica puede revisarse sin tocar el código.
"""
# Path: localizar el archivo criteria.tsv con la rúbrica.
from pathlib import Path

# DIMENSIONS: las cinco dimensiones y sus cuatro criterios.
from .scoring import DIMENSIONS


def load_criteria():
    """Lee criteria.tsv (código | nombre | definición | cinco niveles | evidencias).

    Comprueba que los criterios coinciden con las dimensiones de scoring.py y que cada uno
    tiene exactamente cinco niveles; si no, la aplicación no arranca.
    """
    criteria = {}
    for line in Path(__file__).with_name("criteria.tsv").read_text(encoding="utf-8").splitlines():
        code, name, definition, *levels, evidence = (part.strip() for part in line.split("|"))
        criteria[code] = {"code": code, "name": name, "definition": definition, "levels": levels, "evidence": evidence}
    expected = [code for _, codes in DIMENSIONS.values() for code in codes]
    if list(criteria) != expected or any(len(item["levels"]) != 5 for item in criteria.values()):
        raise ValueError("El catálogo MRPS-IoT debe definir cinco niveles para cada criterio")
    return criteria


CRITERIA = load_criteria()
