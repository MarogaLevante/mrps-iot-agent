# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Configuración de la aplicación.

Los valores se leen de variables de entorno; al ejecutar con Python también se cargan
del archivo .env (ver app/__init__.py). Ningún valor secreto se escribe en el código.
"""
# getenv: leer la configuración de las variables de entorno (o del archivo .env).
from os import getenv
# Path: construir las rutas de la base de datos y de las carpetas del proyecto.
from pathlib import Path

# Carpeta del proyecto y base de datos (por defecto, mrps_iot.db en esa carpeta).
BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = Path(getenv('MRPS_DB_PATH', str(BASE_DIR / 'mrps_iot.db')))
# Segundos que se escuchan los anuncios mDNS y SSDP en cada búsqueda.
MDNS_SCAN_SECONDS = 4
SSDP_SCAN_SECONDS = 3
# Identificación de la aplicación en las consultas web (NVD y páginas oficiales).
USER_AGENT = 'MRPS-IoT-Agent/1.0 (academic research)'
# Ejemplos: al arrancar se cargan los cinco casos del capítulo 5 ya evaluados (app/ejemplos.py).
EXAMPLES = getenv('MRPS_EJEMPLOS', '1') != '0'
# Alertas: consulta diaria a la NVD (se puede desactivar con MRPS_NVD_WATCH=0).
NVD_WATCH = getenv('MRPS_NVD_WATCH', '1') != '0'
NVD_API_KEY = getenv('MRPS_NVD_API_KEY') or None
# Sin clave, la NVD admite 5 peticiones cada 30 s; con clave, 50. Se respeta con una pausa.
NVD_PAUSE_SECONDS = 1.0 if NVD_API_KEY else 6.5
