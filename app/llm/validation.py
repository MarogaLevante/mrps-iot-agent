# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Validación de la respuesta del agente.

El modelo de lenguaje puede equivocarse o inventar fuentes. Por eso ninguna propuesta
se acepta tal cual: aquí se comprueba que cada nivel numérico (0-4) cite una URL que
haya aparecido realmente en las búsquedas web de esa ejecución. Si no es así, el nivel
se convierte en NE y se deja constancia del motivo.
"""
# urlsplit/urlunsplit: normalizar las URL para compararlas con las de la búsqueda.
from urllib.parse import urlsplit, urlunsplit

# CRITERIA: los códigos de criterio válidos (CF1 a FV4).
from ..framework import CRITERIA

VALID_LEVELS = {"0", "1", "2", "3", "4", "NE"}


def normalize_url(url):
    """Normaliza una URL para compararla: sin fragmento (#...), sin barra final y con el dominio en minúsculas."""
    if not url:
        return None
    try:
        parts = urlsplit(url.strip())
    except (ValueError, AttributeError):
        return None
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        return None
    path = parts.path.rstrip("/")
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, parts.query, ""))


def validate_assessment(raw, retrieved_urls):
    """Convierte la respuesta del agente en una lista de propuestas verificadas.

    Devuelve (propuestas, especificaciones). Siempre hay una propuesta por criterio:
    los que el agente no evalúa quedan como NE.
    """
    retrieved = {normalize_url(u) for u in retrieved_urls if normalize_url(u)}
    proposals = []
    seen = set()

    for item in (raw or {}).get("criterios", []) or []:
        code = str(item.get("codigo", "")).strip().upper()
        if code not in CRITERIA or code in seen:
            continue  # se ignoran códigos desconocidos y duplicados
        seen.add(code)

        proposed = str(item.get("nivel", "NE")).strip().upper()
        source_url = (item.get("fuente_url") or "").strip() or None
        verified = normalize_url(source_url) in retrieved if source_url else False
        value, note = proposed, None

        if proposed not in VALID_LEVELS:
            value, note = "NE", f"Nivel no válido ({proposed}); se registra como NE."
        elif proposed != "NE" and not (verified and str(item.get("cita") or "").strip()):
            value = "NE"
            note = ("Falta una cita o una fuente recuperada en esta búsqueda; "
                    f"el nivel propuesto ({proposed}) se descarta.")

        proposals.append({
            "criterion": code,
            "proposed_value": proposed,
            "value": value,
            "justification": (item.get("justificacion") or "").strip(),
            "source_url": source_url,
            "excerpt": (item.get("cita") or None),
            "confidence": _confidence(item.get("confianza")),
            "verified": verified,
            "note": note,
        })

    for code in CRITERIA:
        if code not in seen:
            proposals.append({
                "criterion": code, "proposed_value": "NE", "value": "NE",
                "justification": "El agente no aportó información sobre este criterio.",
                "source_url": None, "excerpt": None, "confidence": 0.0,
                "verified": False, "note": "Criterio no evaluado por el agente.",
            })

    order = list(CRITERIA)
    proposals.sort(key=lambda p: order.index(p["criterion"]))
    specs = dict((raw or {}).get("especificaciones") or {})
    functions = []
    for item in specs.get("funciones") or []:
        url = item.get("fuente_url")
        name = str(item.get("nombre") or "").strip()
        kind = item.get("tipo")
        if not name or kind not in {"principal", "secundaria"} or normalize_url(url) not in retrieved:
            continue
        offline = item.get("sin_internet")
        excerpt = str(item.get("cita_sin_internet") or "").strip()
        if offline not in {"si", "no", "parcial"} or not excerpt:
            offline = "desconocido"
        functions.append({"nombre": name, "tipo": kind, "sin_internet": offline,
                          "fuente": url, "cita": excerpt})
    specs["funciones"] = functions
    essential = {item["sin_internet"] for item in functions if item["tipo"] == "principal"}
    cf1 = next(item for item in proposals if item["criterion"] == "CF1")
    allowed = {
        frozenset({"si"}): {"4"},
        frozenset({"no"}): {"0"},
        frozenset({"parcial"}): {"1", "2", "3"},
    }
    supported = allowed.get(frozenset(essential), {"1", "2", "3"} if essential else set())
    if cf1["value"] != "NE" and ("desconocido" in essential or cf1["value"] not in supported):
        cf1.update(value="NE", note="Falta evidencia coherente sobre las funciones principales sin Internet.")
    return proposals, specs


def _confidence(value):
    """Confianza entre 0 y 1; 0,5 si el modelo no da un número válido."""
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return 0.5
