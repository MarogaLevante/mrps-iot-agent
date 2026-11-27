# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Lectura automática de la fecha de fin de soporte en páginas oficiales.

Solo para los modelos con una página oficial conocida (Philips Hue Bridge v1 y los Nest
Learning Thermostat antiguos). Si la fecha no aparece o es ambigua, se conserva la evidencia
anterior en lugar de inventar un valor.
"""
# re: buscar la fecha de fin de soporte en el texto de la página oficial.
import re
# date: convertir la fecha encontrada.
from datetime import date
# HTMLParser: extraer el texto de la página oficial del fabricante.
from html.parser import HTMLParser

# httpx: descargar la página oficial de soporte.
import httpx

HUE_URL = "https://www.philips-hue.com/en-us/support/legal/end-of-support-policy"
NEST_URL = "https://support.google.com/googlehome/answer/16233096?hl=en"
MONTHS = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)
MONTH_PATTERN = "|".join(MONTHS)


class VisibleText(HTMLParser):
    """Extrae el texto visible de una página HTML (sin scripts ni estilos)."""
    def __init__(self):
        """Prepara la lista donde se acumulan los fragmentos de texto visible de la página."""
        super().__init__()
        self.parts = []
        self.hidden = None

    def handle_starttag(self, tag, attrs):
        """Empieza a ignorar el contenido de <script> y <style>."""
        if tag in {"script", "style"}:
            self.hidden = tag

    def handle_endtag(self, tag):
        """Vuelve a recoger texto al cerrar la etiqueta ignorada."""
        if tag == self.hidden:
            self.hidden = None

    def handle_data(self, data):
        """Guarda el texto visible."""
        if self.hidden is None:
            self.parts.append(data)


def hue_date(text):
    """Fecha de fin de soporte del Hue Bridge v1 en la página de Philips Hue."""
    dates = set(re.findall(
        rf"Philips Hue bridge V1\s+(\d{{1,2}})\s+({MONTH_PATTERN})\s+(\d{{4}})", text, re.I
    ))
    return _single_date(dates)


def nest_date(text):
    """Fecha del aviso de fin de soporte de los Nest Learning Thermostat."""
    if not re.search(r"End of support for Nest Learning Thermostats", text, re.I):
        raise ValueError("No se encontró el aviso oficial del modelo")
    dates = {
        (day, month, year) for month, day, year in re.findall(
            rf"(?:starting on|starting from|starting)\s+({MONTH_PATTERN})\s+(\d{{1,2}}),\s*(\d{{4}})",
            text, re.I
        )
    }
    return _single_date(dates)


def _single_date(dates):
    """Exige una única fecha: si hay varias o ninguna, la consulta se considera ambigua."""
    if len(dates) != 1:
        raise ValueError("La fecha oficial es ambigua o no está disponible")
    day, month, year = dates.pop()
    return date(int(year), MONTHS.index(month.title()) + 1, int(day))


def official_source(device):
    """URL oficial y función de extracción para el modelo, o None si no hay fuente automática."""
    maker = (device["manufacturer"] or "").strip().casefold()
    model = (device["model"] or "").strip().casefold()
    if maker in {"signify", "signify / philips hue", "philips", "philips hue"} and model in {
        "philips hue bridge v1", "hue bridge v1", "bridge v1", "hue bridge v1 (bsb001)"
    }:
        return HUE_URL, hue_date
    if maker in {"google", "google nest", "nest"} and model in {
        "nest learning thermostat (1st gen)", "nest learning thermostat (2nd gen)",
        "nest learning thermostat (2nd gen, europe version)",
        "nest learning thermostat (2.ª gen., europa)",
    }:
        return NEST_URL, nest_date
    return None


async def fetch_support(source):
    """Descarga la página oficial y extrae la fecha de fin de soporte."""
    url, extract = source
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(url)
        response.raise_for_status()
    parser = VisibleText()
    parser.feed(response.text)
    return extract(" ".join(" ".join(parser.parts).split()))
