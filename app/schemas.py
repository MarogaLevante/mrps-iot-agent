# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Modelos de datos que la API valida en cada petición (Pydantic)."""
# date: validar las fechas de fin de soporte.
from datetime import date
# Annotated: añadir restricciones (longitud, formato) a los tipos de los campos.
from typing import Annotated

# pydantic: comprobar automáticamente que los datos recibidos por la API son correctos.
from pydantic import BaseModel, Field, StringConstraints
class ManualDevice(BaseModel):
    """Dispositivo añadido a mano (por ejemplo, uno que no se anuncia en la red)."""
    ip: str | None = None
    hostname: str | None = None
    manufacturer: str | None = None
    model: str | None = None
    device_type: str | None = None
class EvidenceIn(BaseModel):
    """Evidencia registrada por la evaluadora: criterio, nivel (0-4 o NE) y fuente."""
    criterion: str
    value: str
    source_type: str = 'manual'
    source_ref: str | None = None
    note: str | None = None
    confidence: float = Field(default=0.8, ge=0, le=1)


class ReferenceIn(BaseModel):
    """Nivel de la evaluación manual de referencia (capítulo 7). No puntúa en el marco."""
    criterion: str
    value: str
    source_ref: Annotated[str, StringConstraints(max_length=1000)] | None = None
    note: Annotated[str, StringConstraints(max_length=2000)] | None = None


class SupportIn(BaseModel):
    """Fecha de fin de soporte con su fuente, que es obligatoria."""
    end_date: date | None = None
    source_ref: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
