# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Descubrimiento mDNS/DNS-SD.

Escucha durante unos segundos los anuncios de los tipos de servicio habituales en los
dispositivos IoT domésticos y recoge, de cada uno, su IP, su nombre de equipo, el servicio
y los campos TXT, que a menudo incluyen el fabricante o el modelo.
"""
# asyncio: ejecutar la búsqueda sin bloquear el servidor web.
import asyncio
# socket: convertir las direcciones IP del anuncio a texto.
import socket

# zeroconf: biblioteca que escucha los anuncios mDNS/DNS-SD de la red local.
from zeroconf import ServiceBrowser, ServiceListener, Zeroconf

# Servicios que se buscan: servidores web, Google Cast, HomeKit, Matter, Spotify Connect,
# impresoras (IPP) y puentes Philips Hue actuales (_hue._tcp, con los TXT bridgeid y modelid).
SERVICE_TYPES = ['_http._tcp.local.', '_https._tcp.local.', '_googlecast._tcp.local.', '_hap._tcp.local.',
                 '_matter._tcp.local.', '_spotify-connect._tcp.local.', '_ipp._tcp.local.',
                 '_ipps._tcp.local.', '_hue._tcp.local.']


def service_types():
    """Tipos de servicio que se buscan."""
    return list(SERVICE_TYPES)


class Collector(ServiceListener):
    """Recoge los anuncios que va recibiendo Zeroconf."""

    def __init__(self, zc):
        """Guarda la conexión de Zeroconf y prepara la lista donde se acumulan los anuncios."""
        self.zc = zc
        self.items = []

    def add_service(self, zc, service_type, name):
        """Pide los datos del servicio anunciado y los guarda en un formato común."""
        info = zc.get_service_info(service_type, name, timeout=1500)
        if not info:
            return
        addresses = []
        for raw in info.addresses:
            try:
                addresses.append(socket.inet_ntop(socket.AF_INET6 if len(raw) == 16 else socket.AF_INET, raw))
            except OSError:
                pass
        # Los campos TXT llegan como bytes: se convierten a texto.
        props = {}
        for k, v in (info.properties or {}).items():
            key = k.decode(errors='ignore') if isinstance(k, bytes) else str(k)
            val = v.decode(errors='ignore') if isinstance(v, bytes) else v
            props[key] = val
        self.items.append({'ip': addresses[0] if addresses else None,
                           'hostname': (info.server or name).rstrip('.'),
                           'service_type': service_type, 'service_name': name,
                           'properties': props, 'source': 'mdns'})

    def update_service(self, *args):
        """Los cambios de un servicio ya visto no se usan."""

    def remove_service(self, *args):
        """Un equipo que deja de anunciarse no se borra: puede estar apagado."""


async def discover_mdns(seconds=4):
    """Escucha los anuncios durante `seconds` segundos y devuelve los recogidos."""
    zc = Zeroconf()
    collector = Collector(zc)
    browsers = [ServiceBrowser(zc, service_type, collector) for service_type in service_types()]
    try:
        await asyncio.sleep(seconds)
        return collector.items
    finally:
        for browser in browsers:
            browser.cancel()
        zc.close()
