# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Configuración común de las pruebas: sin ejemplos al arrancar, para que cada prueba controle sus datos."""
import os

os.environ["MRPS_EJEMPLOS"] = "0"
