# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Los cinco casos retrospectivos del capítulo 5 de la memoria.

Cada ficha recoge lo que documentan las fuentes anteriores al cese (Tablas 11 a 13): qué
funciones conserva el producto sin la nube del fabricante y qué niveles se asignaron. La
aplicación los muestra como ejemplos ya evaluados; no son evidencia del producto actual.
"""
# dataclass: definir de forma compacta las fichas de los casos (funciones, niveles y fuentes).
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Function:
    """Función del producto y si depende de la nube del fabricante."""
    name: str
    kind: str            # "principal" o "secundaria"
    requires_cloud: bool  # True: deja de funcionar si cae la nube del fabricante
    source: str          # código de la fuente del capítulo 5


@dataclass(frozen=True)
class Level:
    """Nivel documentado de un criterio en la ficha del capítulo 5, con su fuente."""
    value: str
    source: str
    justification: str


@dataclass(frozen=True)
class Profile:
    """Caso del capítulo 5: identidad, fin de soporte, funciones y niveles de su ficha."""
    case: str            # código de la ficha del capítulo 5
    manufacturer: str
    model: str
    device_type: str
    support_end: str | None
    cessation: str
    functions: tuple[Function, ...]
    levels: dict = field(default_factory=dict)


# Fuentes anteriores al cese (Tabla 12 de la memoria).
SOURCES = {
    "H1": "https://webarchive-beta.loc.gov/playback-services/general/20240224010919mp_/https%3A/www.philips-hue.com/en-us/support/end-of-support-policy",
    "H2": "https://developers.meethue.com/important-news-about-bridge-v1/",
    "T1": "https://support.google.com/googlehome/thread/429613486/support-changes-to-our-earliest-generation-nest-learning-thermostats?hl=en",
    "D1": "https://www.googlenestcommunity.com/t5/Blog/Final-Reminder-Support-for-Dropcam-Dropcam-Pro-and-Nest-Secure-ends-on/ba-p/610725",
    "S1": "https://www.googlenestcommunity.com/t5/Blog/Final-Reminder-Support-for-Dropcam-Dropcam-Pro-and-Nest-Secure-ends-on/ba-p/610725",
    "I1": "https://pypi.org/project/insteonlocal/0.40/",
}

PROFILES = {
    "hue-bridge-v1": Profile(
        case="H", manufacturer="Signify / Philips Hue", model="Hue Bridge v1 (BSB001)",
        device_type="smart-lighting", support_end="2020-04-30",
        cessation="Retirada programada de la nube y del soporte",
        functions=(
            Function("Encender, apagar y regular las luces ya enlazadas desde la red local", "principal", False, "H2"),
            Function("Control remoto y por voz a través de la nube", "secundaria", True, "H2"),
        ),
        levels={
            "CF2": Level("3", "H2", "Se anunció el control local del puente existente tras la retirada de la nube."),
            "CF4": Level("3", "H2", "Se conserva el control de las luces enlazadas, aunque se pierde el acceso remoto."),
            "IT1": Level("3", "H2", "El aviso técnico confirma el control local sin acreditar todos los flujos de configuración."),
            "CS2": Level("3", "H1", "El aviso comunica cuándo cesan las actualizaciones, incluidas las de seguridad."),
            "FV3": Level("3", "H1", "El aviso previo, fechado, explica el calendario y sus consecuencias."),
            "FV4": Level("3", "H2", "El control local es una alternativa de continuidad publicada."),
        },
    ),
    "nest-termostato-2g": Profile(
        case="T", manufacturer="Google Nest", model="Nest Learning Thermostat (2.ª gen., Europa)",
        device_type="thermostat", support_end="2025-10-25",
        cessation="Retirada de las aplicaciones y de las actualizaciones",
        functions=(
            Function("Regular la calefacción con los ajustes y horarios guardados en el equipo", "principal", False, "T1"),
            Function("Control remoto desde la aplicación", "secundaria", True, "T1"),
        ),
        levels={
            "CF2": Level("3", "T1", "El equipo conserva el ajuste y la programación tras retirar el servicio conectado."),
            "CF3": Level("3", "T1", "Su interfaz física mantiene las funciones térmicas principales sin la aplicación."),
            "CF4": Level("3", "T1", "Se conservan ajustes y horarios, con pérdida de las prestaciones conectadas."),
            "CS2": Level("3", "T1", "Se publica la fecha de cese de las actualizaciones de las generaciones afectadas."),
            "FV3": Level("3", "T1", "El aviso se dio con seis meses de antelación y explica las pérdidas y la continuidad."),
            "FV4": Level("2", "T1", "Continuidad local parcial y oferta de sustitución, sin restaurar el control conectado."),
        },
    ),
    "dropcam-pro": Profile(
        case="D", manufacturer="Google Nest", model="Dropcam Pro",
        device_type="camera", support_end="2024-04-08",
        cessation="Retirada programada del servicio de cámara",
        functions=(
            Function("Emitir vídeo en directo y grabar", "principal", True, "D1"),
        ),
        levels={
            "CF2": Level("0", "D1", "El cese del servicio impide las funciones esenciales de la cámara."),
            "CF4": Level("0", "D1", "El aviso comunica el fin del funcionamiento y de las nuevas grabaciones."),
            "RM1": Level("2", "D1", "Los clips pueden conservarse mediante descarga, con limitaciones de alcance y plazo."),
            "FV3": Level("4", "D1", "Aviso previo reiterado, instrucciones para conservar los clips y oferta de transición."),
            "FV4": Level("1", "D1", "La alternativa publicada sustituye la cámara; la descarga no prolonga su funcionamiento."),
        },
    ),
    "nest-secure": Profile(
        case="S", manufacturer="Google Nest", model="Nest Secure (Nest Guard)",
        device_type="alarm", support_end="2024-04-08",
        cessation="Retirada del acceso remoto a la alarma",
        functions=(
            Function("Control y avisos de la alarma desde la aplicación", "principal", True, "S1"),
        ),
        levels={
            "FV3": Level("4", "S1", "El recordatorio acredita un aviso anterior, comunicaciones adicionales e instrucciones de transición."),
            "FV4": Level("1", "S1", "Se ofrece una alarma distinta; la migración de la cerradura no acredita la continuidad de Nest Guard."),
        },
    ),
    "insteon-hub2": Profile(
        case="I", manufacturer="Insteon", model="Hub 2 (2245-222)",
        device_type="smart-home-hub", support_end=None,
        cessation="Interrupción abrupta (abril de 2022) y reactivación posterior",
        functions=(
            Function("Controlar interruptores y reguladores desde la aplicación oficial", "principal", True, "I1"),
            Function("Controlar interruptores y reguladores con la API HTTP local del hub", "secundaria", False, "I1"),
        ),
        levels={
            "CF2": Level("2", "I1", "La biblioteca local controlaba interruptores y reguladores, sin documentar las automatizaciones."),
            "CF3": Level("2", "I1", "La vía de terceros sustituye parte de las funciones de la aplicación."),
            "IT1": Level("2", "I1", "Existe control local de parte de los dispositivos probados."),
            "IT3": Level("1", "I1", "La documentación de terceros acredita una interfaz local de alcance limitado."),
            "RM2": Level("2", "I1", "La integración alternativa se limita a los tipos de dispositivo documentados."),
        },
    ),
}
