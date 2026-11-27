# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Descubrimiento SSDP/UPnP.

Un mismo equipo suele responder varias veces (una por servicio). Se agrupan las respuestas
por dirección IP y, si el equipo publica una descripción UPnP en la red local, se lee su
fabricante y su modelo. Solo se consultan direcciones privadas y con un tiempo máximo corto.
"""
# asyncio: ejecutar la búsqueda sin bloquear el servidor web.
import asyncio
# ipaddress: comprobar que una dirección es privada (de la red local) antes de consultarla.
import ipaddress
# socket: enviar la petición SSDP por multidifusión y recibir las respuestas.
import socket
# time: limitar el tiempo de escucha de respuestas.
import time
# ElementTree: leer la descripción UPnP (XML) con el fabricante y el modelo.
import xml.etree.ElementTree as ET
# urlparse: separar la dirección de la descripción UPnP en sus partes.
from urllib.parse import urlparse
# urlopen: descargar la descripción UPnP del propio dispositivo.
from urllib.request import urlopen

M_SEARCH = ('M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\n'
            'MX: 2\r\nST: ssdp:all\r\n\r\n').encode()
DESCRIPTION_FIELDS = {"manufacturer", "modelName", "modelNumber", "friendlyName", "serialNumber",
                      "mrpsSimulated", "mrpsPerfil"}
MAX_DESCRIPTIONS = 20


def _parse(data):
    """Cabeceras de una respuesta SSDP, con los nombres en minúsculas."""
    headers = {}
    for line in data.decode('utf-8', errors='ignore').split('\r\n')[1:]:
        if ':' in line:
            key, value = line.split(':', 1)
            headers[key.strip().lower()] = value.strip()
    return headers


def _local_url(location, ip):
    """Solo se lee la descripción si apunta al mismo equipo y a una dirección privada."""
    try:
        url = urlparse(location or '')
        host = ipaddress.ip_address(url.hostname or '')
    except ValueError:
        return None
    if url.scheme != 'http' or str(host) != ip or not host.is_private:
        return None
    return url.geturl()


def read_description(location, ip, timeout=1.5):
    """Lee fabricante, modelo y nombre de la descripción UPnP del equipo (solo en la red local)."""
    url = _local_url(location, ip)
    if not url:
        return {}
    try:
        with urlopen(url, timeout=timeout) as response:
            root = ET.fromstring(response.read(200_000))
    except Exception:
        return {}
    props = {}
    for element in root.iter():
        name = element.tag.rsplit('}', 1)[-1]
        if name in DESCRIPTION_FIELDS and element.text and element.text.strip() and name not in props:
            props[name] = element.text.strip()
    if props.pop('mrpsSimulated', None) == 'true':
        props['simulated'] = 'true'
    if 'mrpsPerfil' in props:
        props['perfil'] = props.pop('mrpsPerfil')
    return props


def _discover(seconds):
    """Envía una búsqueda M-SEARCH y agrupa por IP las respuestas recibidas durante `seconds` segundos."""
    by_ip = {}
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    sock.settimeout(.4)
    try:
        sock.sendto(M_SEARCH, ('239.255.255.250', 1900))
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                data, addr = sock.recvfrom(65535)
            except socket.timeout:
                continue
            headers = _parse(data)
            item = by_ip.setdefault(addr[0], {'ip': addr[0], 'hostname': None, 'server': None, 'st': [],
                                              'usn': None, 'location': None, 'source': 'ssdp'})
            item['server'] = item['server'] or headers.get('server')
            item['location'] = item['location'] or headers.get('location')
            item['usn'] = item['usn'] or headers.get('usn')
            if headers.get('st') and headers['st'] not in item['st']:
                item['st'].append(headers['st'])
    finally:
        sock.close()
    devices = list(by_ip.values())
    for item in devices[:MAX_DESCRIPTIONS]:
        props = read_description(item['location'], item['ip'])
        if props:
            item['properties'] = props
    return devices


async def discover_ssdp(seconds=3):
    """Versión asíncrona de _discover: se ejecuta en un hilo para no bloquear el servidor."""
    return await asyncio.to_thread(_discover, seconds)
