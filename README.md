# MRPS-IoT Agent

> Desarrollado como parte del **Trabajo Fin de Estudios del Grado en Ingeniería Informática** de la **Universidad Internacional de La Rioja (UNIR)**.
> Autora: **Margarita Fernández García** · Licencia: **MIT** (ver `LICENSE`).

MRPS-IoT Agent comprueba qué les pasaría a los dispositivos IoT de una casa si su fabricante deja de darles soporte o desaparece. Se ejecuta en el propio ordenador, dentro de la red doméstica: descubre los dispositivos de la red, busca con un agente de IA la documentación pública de cada modelo, los evalúa con el marco MRPS-IoT (cinco dimensiones y veinte criterios) y avisa cuando se acerca el fin del soporte o aparecen vulnerabilidades nuevas.

## Qué hace

- **Casos del capítulo 5.** Al abrirla aparecen, ya evaluados, los cinco casos reales de la memoria: Philips Hue Bridge v1, Nest Learning Thermostat, Dropcam Pro, Nest Secure e Insteon Hub 2.
- **Vista rápida.** Cada dispositivo es una tarjeta con el estado de su soporte y cinco puntos de color, uno por dimensión. Su ficha muestra las dimensiones afectadas en lenguaje sencillo.
- **Descubrimiento** de los dispositivos de la red local por mDNS y SSDP, y alta manual de los que no se anuncian.
- **Agente de IA (Claude)** que busca la documentación pública del modelo y propone un nivel para cada criterio, con su fuente y una cita. Ninguna propuesta cuenta hasta que una persona la acepta.
- **Evaluación MRPS-IoT** con evidencias de fuente obligatoria, su cobertura y cinco escenarios de pérdida del servicio.
- **Seguimiento del fin de soporte y alertas**, en el panel y, si se configura, por correo.
- **Evaluación de referencia** de veinte dispositivos, para medir cuánto coincide el agente con una valoración manual (capítulo 7).

## Instalación

Necesitas Python 3.11 o posterior y, para usar el agente, una clave de la API de Claude. Todo se hace desde una terminal abierta en la carpeta `mrps-iot-agent`, esté donde esté.

1. Descomprime el ZIP o clona el repositorio:

   ```sh
   git clone https://github.com/MarogaLevante/mrps-iot-agent.git
   ```

2. Abre una terminal en la carpeta `mrps-iot-agent`. En Windows, abre la carpeta en el Explorador de archivos, haz clic derecho en un espacio vacío y elige **Abrir en Terminal**. En macOS y Linux, usa `cd` hasta la carpeta.
3. Crea el archivo de configuración y escribe en él tu clave de Claude (apartado [Configurar Claude](#configurar-claude)):

   ```powershell
   Copy-Item .env.example .env      # Windows (PowerShell)
   ```

   ```sh
   cp .env.example .env             # macOS y Linux
   ```

4. Crea el entorno virtual e instala las dependencias. Solo hace falta la primera vez:

   ```powershell
   python -m venv .venv                                        # Windows (PowerShell)
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

   ```sh
   python3 -m venv .venv                                       # macOS y Linux
   .venv/bin/python -m pip install -r requirements.txt
   ```

   En Windows, si `python` no se reconoce, usa `py` en su lugar.

## Arrancar la aplicación

Cada vez que quieras usarla, desde la misma carpeta:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app           # Windows (PowerShell)
```

```sh
.venv/bin/python -m uvicorn app.main:app                       # macOS y Linux
```

Abre [http://127.0.0.1:8000](http://127.0.0.1:8000). Para detenerla, pulsa Ctrl+C en la terminal. Los datos se guardan en el archivo `mrps_iot.db` de la carpeta. Si el puerto 8000 está ocupado, añade `--port 8001` al final del comando y abre ese puerto.

Problemas frecuentes:

- **Aparece «Defaulting to user installation» al instalar.** Las dependencias se están instalando fuera de `.venv`. Repite el comando con la ruta del Python de `.venv`, como arriba.
- **Error `ModuleNotFoundError` al arrancar** (por ejemplo, `httpx._client`). La instalación de `.venv` está incompleta. Borra la carpeta `.venv` y repite el paso 4.
- **Windows pide permiso de red.** Permite el acceso en redes privadas.

## Uso paso a paso

1. **Casos del capítulo 5.** Las cinco tarjetas marcadas como **Caso del capítulo 5** muestran cómo resume el marco cada caso: rojo, dimensión afectada; ámbar, afectada en parte; verde, sin problemas; gris, sin información. Al pulsar una, su ficha explica qué dimensiones están afectadas. Estos ejemplos no consultan a Claude.
2. **Tus dispositivos.** Pulsa **Buscar en mi red**. Si un equipo no aparece, pulsa **Añadir a mano** y escribe su fabricante y su modelo.
3. **El agente.** Al pulsar la tarjeta de un dispositivo real, Claude busca su documentación pública y propone un nivel para cada criterio. Tarda entre 1 y 3 minutos. Mientras no lo revises, la ficha marca el resultado como **provisional**.
4. **La revisión.** Pulsa **Ver el estudio detallado**. Cada propuesta muestra su fuente y su cita: acepta las que estén bien respaldadas y rechaza las demás. Solo las aceptadas cuentan.
5. **La puntuación.** En **Ver puntuación y cobertura** aparecen la puntuación de 0 a 100, la cobertura y los cinco escenarios. Una puntuación con poca cobertura es solo orientativa.

Todo lo demás está en **Opciones avanzadas**, al final de la página, en cuatro bloques:

| Bloque | Para qué sirve |
|---|---|
| 1 · Estudio del dispositivo | Ver qué hace el dispositivo elegido, sus 20 criterios, la puntuación con su cobertura, las propuestas de Claude para aceptarlas o rechazarlas y registrar evidencia a mano |
| 2 · Soporte y alertas | Registrar fechas de fin de soporte, ver las alertas y probar el correo |
| 3 · Evaluación del agente (capítulo 7) | Valorar los 20 dispositivos de referencia, lanzar a Claude sobre ellos y calcular el acuerdo |
| 4 · Datos de red | Ver qué anunció cada equipo en la red y con qué confianza se identificó |

## Configurar Claude

1. Crea una clave en la consola de Anthropic y activa allí la herramienta de búsqueda web.
2. Escribe la clave en `ANTHROPIC_API_KEY` dentro de `.env`. **No subas nunca `.env` a GitHub**: ya está excluido en `.gitignore`.
3. Detén la aplicación (Ctrl+C) y vuelve a arrancarla para que lea la clave.

Variables opcionales: `MRPS_CLAUDE_MODEL` (por defecto `claude-sonnet-5-5`), `MRPS_MAX_SEARCHES` (por defecto 8), `MRPS_MAX_OUTPUT_TOKENS` (por defecto 16000; límite de la respuesta de Claude) y `MRPS_WEB_SEARCH_TOOL` (por defecto `web_search_20250305`). Cada estudio registra las búsquedas y los tokens consumidos; consulta los precios vigentes en la documentación de Anthropic.

**Privacidad:** al proveedor solo se envían el fabricante, el modelo y el tipo del dispositivo. Nunca se envían su IP, su MAC ni el nombre del equipo.

## Buscar dispositivos en la red

La búsqueda escucha los anuncios mDNS y SSDP de la red local. Busca dispositivos únicamente en una red propia o en la que tengas autorización; la aplicación no realiza pruebas intrusivas.

En Windows, la primera vez que arranques la aplicación puede aparecer un aviso del cortafuegos: permite el acceso en **redes privadas**, o la búsqueda no recibirá los anuncios de los dispositivos.

**Cómo identifica cada equipo:**

- Por mDNS, a partir de los campos del anuncio. Los puentes Philips Hue se reconocen por su servicio `_hue._tcp` y su identificador de modelo (BSB001 es la primera generación y BSB002 la segunda). En impresoras se usan `usb_mfg` y `usb_mdl`.
- Por SSDP, agrupando las respuestas de cada equipo por IP y leyendo su descripción UPnP, solo en direcciones privadas y del mismo equipo que respondió. Un equipo que ya respondió por mDNS no se duplica.
- Cada identificación lleva un nivel de confianza. Si falta el modelo, aparece como **Desconocido** y puedes completarlo añadiendo el equipo a mano.

Un resultado vacío no demuestra que la red no tenga dispositivos IoT.

## Estudio con el agente y revisión humana

El agente busca documentación pública del modelo (páginas del fabricante, políticas de soporte, documentación técnica, Home Assistant, NVD…), extrae sus especificaciones (protocolos, control local, dependencia de la nube y de la cuenta, mecanismo de actualización, fecha de fin de soporte y firmware alternativo) y propone un nivel de 0 a 4, o NE, para cada criterio.

Salvaguardas:

- **Verificación de fuentes.** Un nivel se descarta (pasa a NE) si su URL no aparece entre los resultados que la búsqueda devolvió realmente o si no va acompañado de una cita. En CF1 se comprueba además que el nivel sea coherente con las funciones principales documentadas.
- **Revisión humana.** Las propuestas quedan pendientes y no cuentan hasta que se aceptan. Al aceptarlas se guardan como evidencias de tipo `agente-ia`. Cada propuesta se acepta o se rechaza una a una, después de abrir su fuente.
- **Contenido de las páginas como dato.** El agente trata las páginas web como evidencia y no sigue ninguna instrucción que contengan.

El estudio se guarda para cada dispositivo. **Volver a investigar** repite la búsqueda.

## Evaluación MRPS-IoT

Cada criterio se valora de 0 a 4 con una evidencia y su fuente. **NE** (no evaluable) indica que falta información y retira el criterio del cálculo, sin contarlo como un cero. La puntuación de cada dimensión es la media de sus criterios evaluables, y la global, la media de las dimensiones con el mismo peso. Con menos del 50 % de los criterios evaluados, el resultado global es orientativo.

En la vista rápida, una dimensión con menos de 50 puntos sobre 100 se muestra como **afectada**, y con 50 a 74, como **afectada en parte**. El estudio detallado muestra los veinte criterios, la cobertura y los cinco escenarios de pérdida del servicio (sin Internet, cierre de la nube, sin aplicación oficial, fin de las actualizaciones y desaparición del fabricante).

## Seguimiento del fin de soporte

En **Opciones avanzadas → Soporte y alertas**, registra para cada dispositivo la fecha que publica su fabricante y la fuente. Si la fuente no indica una fecha, deja el campo vacío. Los estados son:

| Estado | Cuándo |
|---|---|
| Fecha a más de 90 días | Quedan más de 90 días |
| Fin próximo | Quedan 90 días o menos, incluido el propio día |
| Soporte finalizado | A partir del día siguiente a la fecha |
| Fecha desconocida | La fuente no publica una fecha |

Para algunos modelos, **Consultar fuente oficial** obtiene la fecha de la página del fabricante y la vuelve a consultar una vez al día:

| Fabricante | Modelo | Fecha publicada |
|---|---|---|
| Philips Hue | Hue Bridge v1 (BSB001) | 2020-04-30 |
| Google Nest | Nest Learning Thermostat (1.ª y 2.ª gen.) | 2025-10-25 |

Si la consulta falla o la fecha es ambigua, se conserva la última evidencia. Un registro manual desactiva la consulta oficial de ese dispositivo. En el estudio detallado, **Usar su fecha de fin de soporte en el seguimiento** pasa al seguimiento la fecha que encontró el agente, solo si es completa y su fuente procede de la búsqueda.

## Alertas

El botón **Alertas** muestra los avisos y cuántos quedan sin leer.

| Señal | Cuándo se genera la alerta |
|---|---|
| Fin de soporte | Quedan 90 días o menos, o la fecha ya ha pasado |
| Cambio de fecha | La fuente publica una fecha de fin de soporte distinta de la anterior |
| Vulnerabilidad nueva | La consulta diaria a la NVD devuelve un CVE que no aparecía antes para ese fabricante y modelo |

- La primera consulta a la NVD de cada dispositivo solo crea la línea base, para no presentar como nuevas vulnerabilidades antiguas.
- Mientras la aplicación está abierta, el soporte se revisa cada hora y la NVD, una vez al día por dispositivo. **Revisar ahora** lanza la revisión en el momento.
- **Correo (opcional):** rellena en `.env` las variables `MRPS_SMTP_*` y el destinatario `MRPS_ALERT_EMAIL_TO` (ver `.env.example`), reinicia la aplicación y pulsa **Enviar correo de prueba** en el apartado de alertas. Las alertas nuevas se envían en un único correo de resumen; si el envío falla, se reintentan en la siguiente revisión.

## Evaluación del agente con veinte dispositivos

En proceso..

## Estructura del código

Cada archivo empieza con una explicación de lo que hace, cada importación lleva un comentario que indica para qué se usa y cada función explica su propósito en su primera línea.

| Archivo | Qué hace |
|---|---|
| `app/main.py` | Servidor web y API: recibe las peticiones del panel y llama a los demás módulos |
| `app/config.py` y `app/__init__.py` | Configuración: lee las opciones y la clave del archivo `.env` |
| `app/db.py` | Base de datos SQLite: dispositivos y evidencias |
| `app/agent.py` | Descubrimiento de dispositivos en la red (no es el agente de IA) |
| `app/discovery/mdns.py` y `app/discovery/ssdp.py` | Escuchan los anuncios mDNS y SSDP de la red local |
| `app/identification.py` | Deduce el fabricante, el modelo y el tipo de cada equipo encontrado |
| `app/criteria.tsv` y `app/framework.py` | La rúbrica del Anexo A: los veinte criterios y sus cinco niveles |
| `app/scoring.py` | Motor de cálculo del marco: dimensiones, escenarios y cobertura |
| `app/overview.py` | Datos de la vista rápida: tarjetas y ficha de cada dispositivo |
| `app/llm/claude_agent.py` | El agente de IA: pide a Claude que busque la documentación y proponga niveles |
| `app/llm/validation.py` | Valida las propuestas: descarta las que no tienen fuente de la búsqueda o cita |
| `app/agent_store.py` | Guarda los estudios del agente y registra si cada propuesta se acepta o se rechaza |
| `app/casos.py`, `app/device_study.py` y `app/ejemplos.py` | Los cinco casos del capítulo 5: sus fichas, su estudio y su carga como ejemplos |
| `app/enrichment/nvd.py` | Consulta de vulnerabilidades (CVE) en la NVD |
| `app/support.py` y `app/support_sources.py` | Seguimiento del fin de soporte y consulta de la página oficial del fabricante |
| `app/alerts.py` | Alertas en el panel y por correo |
| `app/reference.py` y `app/conjunto_referencia.py` | Evaluación de referencia (capítulo 7): tus niveles, el acuerdo con Claude y los veinte modelos |
| `app/schemas.py` | Comprueba que los datos que llegan a la API son correctos |
| `templates/index.html` | El panel web: la página y su código JavaScript |
| `templates/assets/` | Estilos y tipografía del panel |
| `tests/` | Pruebas automáticas |

## Pruebas automáticas

```powershell
.\.venv\Scripts\python.exe -m pytest                         # Windows (PowerShell)
```

```sh
.venv/bin/python -m pytest                                     # macOS y Linux
```

Las pruebas no llaman a Claude, a la NVD ni al correo: usan respuestas simuladas.

## API

La lista completa de rutas, con sus parámetros, está en [/docs](http://127.0.0.1:8000/docs). Las principales son:

| Grupo | Rutas |
|---|---|
| Dispositivos | `POST /api/scan`, `GET /api/devices`, `POST /api/devices/manual` |
| Vista rápida y evaluación | `GET /api/devices/{id}/overview`, `GET /api/framework`, `POST /api/devices/{id}/evidence`, `GET /api/devices/{id}/evaluation` |
| Vulnerabilidades | `GET /api/devices/{id}/nvd` |
| Agente | `POST` y `GET /api/devices/{id}/agent`, `POST /api/agent/proposals/{id}/accept` o `reject` |
| Soporte | `GET /api/support`, `PUT /api/devices/{id}/support`, `POST /api/devices/{id}/support/official` |
| Alertas | `GET /api/alerts`, `POST /api/alerts/check`, `POST /api/alerts/test-email` |
| Evaluación de referencia | `GET` y `PUT /api/devices/{id}/reference`, `GET /api/reference/agreement` |


## Uso de herramientas de inteligencia artificial

Durante el desarrollo se han utilizado asistentes de inteligencia artificial como apoyo a la programación y a la revisión del código, con conocimiento y autorización del director del TFE. Su uso se declara en la memoria del trabajo.

## Licencia

MIT. Consulta el archivo `LICENSE`.

La aplicación incluye la tipografía **Source Sans 3**, de Adobe, distribuida con la licencia SIL Open Font License 1.1 (`templates/assets/fonts/OFL.txt`). Se sirve desde la propia aplicación, por lo que el panel no descarga nada de servidores externos.
