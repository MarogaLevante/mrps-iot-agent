# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Identificación heurística de los dispositivos descubiertos.

A partir de lo que anuncia cada equipo (campos TXT de mDNS, tipo de servicio o descripción
UPnP) se propone fabricante, modelo y tipo. El resultado lleva un nivel de confianza
(Tabla 18 de la memoria): es una propuesta, no una certeza.
"""
# json guarda los datos anunciados; re busca palabras clave del fabricante y el modelo.
import json, re

PRINTER_SERVICES = {"_ipp._tcp.local", "_ipps._tcp.local"}
MDNS_DEVICE_TYPES = {
    "_googlecast._tcp.local": "smart-home",
    "_hap._tcp.local": "smart-home",
    "_matter._tcp.local": "matter-device",
    "_hue._tcp.local": "smart-lighting",
    **dict.fromkeys(PRINTER_SERVICES, "printer"),
}


# Puentes Philips Hue: el modelo se publica como modelid (mDNS) o modelNumber (UPnP).
HUE_MODELS = {"BSB001": "Hue Bridge v1 (BSB001)", "BSB002": "Hue Bridge v2 (BSB002)"}
HUE_MANUFACTURER = "Signify / Philips Hue"


def hue_model(code):
    """Nombre comercial de un puente Hue a partir de su identificador de modelo (BSB001, BSB002)."""
    return HUE_MODELS.get((code or "").strip().upper())


def identify_mdns(raw):
    """Fabricante, modelo, tipo y confianza a partir de un anuncio mDNS (campos TXT y tipo de servicio)."""
    service = (raw.get("service_type") or "").lower().rstrip(".")
    fields = {
        key.casefold(): value.strip()
        for key, value in (raw.get("properties") or {}).items()
        if isinstance(value, str) and value.strip()
    }
    manufacturer = fields.get("manufacturer")
    model = fields.get("model") or fields.get("modelname")
    if service in PRINTER_SERVICES:
        manufacturer = fields.get("usb_mfg") or manufacturer
        model = fields.get("usb_mdl") or model
        # IPP's ty is a description. Use it for the model only when the
        # announced manufacturer identifies its prefix.
        if manufacturer and not model:
            description = fields.get("ty", "")
            if description[:len(manufacturer)].casefold() == manufacturer.casefold():
                suffix = description[len(manufacturer):]
                if suffix.startswith(" "):
                    model = suffix.strip() or None
    if service in {"_googlecast._tcp.local", "_hap._tcp.local"}:
        model = model or fields.get("md")
    if service == "_hue._tcp.local":
        manufacturer = HUE_MANUFACTURER
        model = hue_model(fields.get("modelid")) or fields.get("modelid")
    device_type = MDNS_DEVICE_TYPES.get(service) or fields.get("tipo")
    confidence = .75 if manufacturer and model else .65 if manufacturer or model else .25
    return manufacturer, model, device_type, confidence


def identify_ssdp(raw):
    """Usa la descripción UPnP si existe; si no, las cabeceras de la respuesta."""
    props = raw.get("properties") or {}
    model = hue_model(props.get("modelNumber"))
    if model or "ipbridge" in (raw.get("server") or "").lower():
        return HUE_MANUFACTURER, model, "smart-lighting", .75 if model else .65
    manufacturer = props.get("manufacturer")
    model = props.get("modelName") or props.get("modelNumber")
    if manufacturer or model:
        return manufacturer, model, None, .75 if manufacturer and model else .65
    return None

KNOWN_PATTERNS=[
(r'philips|hue','Signify / Philips Hue',None,'smart-lighting'),
(r'googlecast|chromecast|google home|nest','Google',None,'smart-home'),
(r'sonos','Sonos',None,'speaker'),
(r'samsung','Samsung',None,'consumer-electronics'),
(r'tplink|tp-link|kasa|tapo','TP-Link',None,'smart-home'),
(r'xiaomi|miio|miot','Xiaomi',None,'smart-home'),
(r'homekit|_hap\.','Apple HomeKit accessory',None,'smart-home'),
(r'shelly','Shelly',None,'smart-plug-relay'),
(r'tuya|smartlife|smart life','Tuya',None,'smart-home'),
(r'matter',None,None,'matter-device')]
def normalize(raw):
    """Convierte un anuncio mDNS o SSDP en un registro de dispositivo con su identificación y su confianza."""
    ssdp = identify_ssdp(raw) if raw.get("source") == "ssdp" else None
    if raw.get("source") == "mdns":
        manufacturer, model, device_type, confidence = identify_mdns(raw)
    elif ssdp:
        manufacturer, model, device_type, confidence = ssdp
    else:
        text=json.dumps(raw,ensure_ascii=False).lower(); manufacturer=model=device_type=None; confidence=.25
        for pattern,manu,mdl,dtype in KNOWN_PATTERNS:
            if re.search(pattern,text,re.I):
                manufacturer=manufacturer or manu; model=model or mdl; device_type=device_type or dtype; confidence=max(confidence,.65)
        props=raw.get('properties') or {}
        for key in ('md','model','modelname','fn'):
            if props.get(key): model=props[key]; confidence=max(confidence,.75); break
    return {'ip':raw.get('ip'),'hostname':raw.get('hostname'),'manufacturer':manufacturer,'model':model,'device_type':device_type,'source':raw.get('source','discovery'),'confidence':confidence,'raw_identity':json.dumps(raw,ensure_ascii=False)}
