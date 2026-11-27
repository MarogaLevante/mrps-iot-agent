# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Descubrimiento de dispositivos en la red local.

Combina los anuncios mDNS y SSDP, identifica cada equipo y lo guarda en la base de datos.
(No confundir con el agente de IA, que está en app/llm/claude_agent.py.)
"""
# Segundos que se escucha la red en cada búsqueda mDNS y SSDP (app/config.py).
from .config import MDNS_SCAN_SECONDS, SSDP_SCAN_SECONDS
# upsert_device: guarda o actualiza en la base de datos cada dispositivo encontrado.
from .db import upsert_device
# discover_mdns: busca dispositivos que se anuncian por mDNS (Bonjour).
from .discovery.mdns import discover_mdns
# discover_ssdp: busca dispositivos que responden por SSDP (UPnP).
from .discovery.ssdp import discover_ssdp
# normalize: deduce fabricante, modelo y tipo a partir de lo que anuncia cada dispositivo.
from .identification import normalize



class MRPSAgent:
    """Agente de descubrimiento: busca, identifica y guarda los dispositivos de la red."""
    async def discover(self):
        """Busca dispositivos por mDNS y SSDP y los guarda.

        Si un equipo publica varios servicios mDNS, se conserva el anuncio más informativo; si
        ya respondió por mDNS, su respuesta SSDP no se duplica. Devuelve los dispositivos con su id.
        """
        mdns = await discover_mdns(MDNS_SCAN_SECONDS)
        ssdp = await discover_ssdp(SSDP_SCAN_SECONDS)
        devices = {}
        for raw in mdns:
            device = normalize(raw)
            key = (device["ip"], device["hostname"])
            previous = devices.get(key)
            # Se conserva un único anuncio como origen del fabricante y del modelo.
            if previous is None or mdns_rank(device) > mdns_rank(previous):
                devices[key] = device

        # Un equipo que ya respondió por mDNS no se duplica con su respuesta SSDP.
        mdns_ips = {device["ip"] for device in devices.values() if device["ip"]}
        ssdp_devices = [normalize(raw) for raw in ssdp if raw.get("ip") not in mdns_ips]
        saved = []
        for device in [*devices.values(), *ssdp_devices]:
            device["id"] = upsert_device(device)
            saved.append(device)
        return saved


def mdns_rank(device):
    """Orden de preferencia entre anuncios del mismo equipo: más confianza, impresora, tipo conocido."""
    return (
        device["confidence"],
        device["device_type"] == "printer",
        device["device_type"] is not None,
    )
