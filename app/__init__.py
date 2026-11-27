# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Al arrancar, carga el archivo .env de la carpeta del proyecto (clave de Claude, correo y NVD).

Las variables que ya existen en el entorno tienen prioridad sobre el archivo.
"""
# os: escribir en las variables de entorno los valores leídos del archivo .env.
import os
# re: expresiones regulares para reconocer las líneas CLAVE=valor del archivo .env.
import re
# Path: construir la ruta del archivo .env de forma independiente del sistema operativo.
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")


def load_env_file(path=ENV_FILE):
    """Lee líneas CLAVE=valor; ignora comentarios y líneas vacías; quita comillas envolventes."""
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except (FileNotFoundError, NotADirectoryError, PermissionError, UnicodeDecodeError):
        return {}
    loaded = {}
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = _LINE.match(line)
        if not match:
            continue
        key, value = match.groups()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key not in os.environ:
            os.environ[key] = value
            loaded[key] = value
    return loaded


load_env_file()
