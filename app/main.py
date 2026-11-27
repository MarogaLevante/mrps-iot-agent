# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Servidor web de MRPS-IoT Agent (FastAPI).

Contiene las rutas de la API REST y del panel, y las tareas periódicas que se ejecutan en
segundo plano: revisión del soporte cada hora, consulta diaria de la NVD y envío del correo
de alertas. La documentación interactiva está en /docs.
"""
# asyncio: tareas en segundo plano (revisiones periódicas) sin bloquear el servidor.
import asyncio
# logging: registrar errores en la consola.
import logging
# os: comprobar si la clave de Claude está configurada.
import os
# asynccontextmanager: definir qué se hace al arrancar y al parar la aplicación.
from contextlib import asynccontextmanager
# SQLiteError: capturar errores de la base de datos en las tareas periódicas.
from sqlite3 import Error as SQLiteError

# httpx: capturar errores de red al consultar la NVD o las páginas de soporte.
import httpx
# Path: localizar las carpetas de plantillas y recursos del panel.
from pathlib import Path
# FastAPI: el servidor web y la API; HTTPException devuelve errores con su mensaje.
from fastapi import FastAPI, HTTPException, Request
# HTMLResponse: devolver la página del panel.
from fastapi.responses import HTMLResponse
# StaticFiles: servir la hoja de estilos y la tipografía del panel.
from fastapi.staticfiles import StaticFiles
# Jinja2Templates: generar la página del panel a partir de templates/index.html.
from fastapi.templating import Jinja2Templates
# MRPSAgent: descubrimiento de dispositivos en la red (mDNS y SSDP).
from .agent import MRPSAgent
# CRITERIA: la rúbrica de los veinte criterios.
from .framework import CRITERIA
# Consulta de la fecha de fin de soporte en la página oficial del fabricante.
from .support_sources import fetch_support, official_source
# Funciones de la base de datos: dispositivos y evidencias.
from .db import init_db,list_devices,get_device,upsert_device,add_evidence,list_evidence
# Modelos que validan los datos que llegan a la API.
from .schemas import ManualDevice,EvidenceIn,SupportIn,ReferenceIn
# reference: evaluación de referencia del agente (capítulo 7).
from . import reference
# device_overview: datos de la vista rápida (tarjetas y ficha).
from .overview import device_overview
# load_examples: carga los cinco casos del capítulo 5 al arrancar.
from .ejemplos import load_examples
# email_settings: configuración del correo de las alertas.
from .alerts import email_settings
# Seguimiento del fin de soporte de cada dispositivo.
from .support import claim_due_sources, review_support, save_support, support_snapshot
# evaluate: el motor de cálculo del marco (dimensiones, escenarios y cobertura).
from .scoring import DIMENSIONS, evaluate
# Consulta de vulnerabilidades (CVE) en la NVD.
from .enrichment.nvd import search_all_cves, search_cves
# Sistema de alertas: crear, listar, marcar como leídas y enviar por correo.
from .alerts import (agent_support_date, devices_due_for_nvd, list_alerts, mark_read,
                     record_cves, send_pending_email, send_test_email)
# Opciones: cargar los ejemplos y vigilar la NVD (y la pausa entre consultas).
from .config import EXAMPLES, NVD_PAUSE_SECONDS, NVD_WATCH
# Casos del capítulo 5: reconocerlos y mostrar el estudio de su ficha.
from .device_study import is_simulated, simulation_key, simulation_rows, simulation_study, study_identity
# Estudios del agente: guardarlos, consultar el último y aceptar o rechazar propuestas.
from .agent_store import decide, latest_run, save_run
# run_assessment: ejecuta el agente de Claude; las excepciones indican falta de clave o respuesta incompleta.
from .llm.claude_agent import AgentIncomplete, AgentNotConfigured, run_assessment
BASE_DIR=Path(__file__).resolve().parent.parent
templates=Jinja2Templates(directory=str(BASE_DIR/'templates'))
CSS_FILE=BASE_DIR/'templates'/'assets'/'dashboard.css'
logger = logging.getLogger(__name__)


async def monitor_support():
    """Tarea en segundo plano: cada hora revisa el soporte, las fuentes oficiales y la NVD y envía el correo pendiente."""
    while True:
        await asyncio.sleep(3600)
        try:
            await asyncio.to_thread(review_support)
            await refresh_official_sources()
            if NVD_WATCH:
                await check_nvd_watch()
            await asyncio.to_thread(send_pending_email)
        except SQLiteError:
            logger.exception("No se pudo completar la revisión del soporte")
        except Exception:
            # Un fallo inesperado no debe detener la monitorización periódica.
            logger.exception("Error inesperado en la revisión periódica del soporte")


async def refresh_official_sources():
    """Vuelve a consultar, una vez al día, la fecha publicada en las páginas oficiales."""
    for device in await asyncio.to_thread(claim_due_sources):
        source = official_source(device)
        if source is None:
            continue
        try:
            end_date = await fetch_support(source)
        except (httpx.HTTPError, ValueError):
            logger.warning("No se pudo actualizar la fuente oficial del dispositivo %s", device["id"])
            continue
        await asyncio.to_thread(save_support, device["id"], end_date, source[0], "refresh")


async def check_nvd_watch(devices=None):
    """Consulta la NVD para los dispositivos pendientes y genera alertas de CVE nuevos."""
    devices = devices if devices is not None else await asyncio.to_thread(devices_due_for_nvd)
    new_total = 0
    for index, device in enumerate(devices):
        if index:
            await asyncio.sleep(NVD_PAUSE_SECONDS)  # respeta el límite de peticiones de la NVD
        query = ' '.join(x for x in [device.get('manufacturer'), device.get('model')] if x)
        try:
            results = await search_all_cves(query)
        except (httpx.HTTPError, ValueError):
            logger.warning("No se pudo consultar la NVD para el dispositivo %s", device["id"])
            continue
        new_total += len(await asyncio.to_thread(record_cves, device, results))
    return new_total


@asynccontextmanager
async def lifespan(app):
    """Arranque y parada: crea las tablas, revisa el soporte y lanza las tareas periódicas."""
    init_db()
    if EXAMPLES:
        await asyncio.to_thread(load_examples)
    await asyncio.to_thread(review_support)
    async with asyncio.TaskGroup() as tasks:
        monitor = tasks.create_task(monitor_support())
        try:
            yield
        finally:
            monitor.cancel()


# Sin número de versión: FastAPI exige un valor, así que se usa un guion.
app = FastAPI(title='MRPS-IoT Agent', version='-', lifespan=lifespan)
app.mount('/assets', StaticFiles(directory=BASE_DIR / 'templates' / 'assets'), name='assets')
agent = MRPSAgent()


scan_lock = asyncio.Lock()
study_lock = asyncio.Lock()


@app.get('/api/framework')
def get_framework():
    """Dimensiones y criterios del marco, para el panel."""
    return list(CRITERIA.values())


@app.get('/api/support')
def get_support():
    """Devuelve el estado del fin de soporte de cada dispositivo y el historial de cambios."""
    return support_snapshot()


@app.put('/api/devices/{device_id}/support')
def update_support(device_id: int, body: SupportIn):
    """Registra a mano la fecha de fin de soporte con su fuente."""
    if not save_support(device_id, body.end_date, body.source_ref):
        raise HTTPException(404, 'Dispositivo no encontrado')
    return support_snapshot()


@app.post('/api/devices/{device_id}/support/official')
async def check_official_support(device_id: int):
    """Consulta la fecha en la fuente oficial del fabricante, si existe para ese modelo."""
    device = await asyncio.to_thread(get_device, device_id)
    if not device:
        raise HTTPException(404, 'Dispositivo no encontrado')
    source = official_source(device)
    if source is None:
        raise HTTPException(422, 'No hay una fuente automática para este fabricante y modelo exactos.')
    try:
        end_date = await fetch_support(source)
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, 'No se pudo verificar la fecha en la fuente oficial. Se conserva la evidencia anterior.')
    await asyncio.to_thread(save_support, device_id, end_date, source[0], "official")
    return await asyncio.to_thread(support_snapshot)


@app.post('/api/support/review')
def run_support_review():
    """Revisa ahora el estado del soporte de todos los dispositivos."""
    review_support()
    return support_snapshot()


@app.get('/',response_class=HTMLResponse)
def home(request: Request):
    """Genera la página del panel web (templates/index.html) con la rúbrica y el estado de la clave de Claude."""
    return templates.TemplateResponse(request=request, name="index.html", context={
        "dimensions": DIMENSIONS,
        "criteria": CRITERIA,
        # Marca para que el navegador recargue la hoja de estilos cuando cambia.
        "asset_rev": int(CSS_FILE.stat().st_mtime) if CSS_FILE.exists() else 0,
        "claude_configured": bool(os.getenv("ANTHROPIC_API_KEY")),
        "email_configured": email_settings() is not None,
    })
@app.get('/api/devices')
def devices():
    """Devuelve todos los dispositivos registrados en la base de datos."""
    return list_devices()
@app.post('/api/devices/manual')
def add_manual(body:ManualDevice):
    """Añade un dispositivo a mano (confianza 1,0 si se indican fabricante y modelo)."""
    d=body.model_dump(); d.update({'source':'manual','confidence':1.0 if body.manufacturer and body.model else .7,'raw_identity':'Introducido manualmente'}); i=upsert_device(d); return {'id':i,'device':get_device(i)}
@app.post('/api/scan')
async def scan():
    """Busca dispositivos en la red (mDNS y SSDP), los identifica y los guarda."""
    async with scan_lock:
        found = await agent.discover()
    devices = list({device["id"]: device for device in found}.values())
    return {'count': len(devices), 'devices': devices}


@app.get('/api/devices/{device_id}')
def device(device_id:int):
    """Datos de un dispositivo, sus evidencias y su perfil MRPS-IoT."""
    item=get_device(device_id)
    if not item: raise HTTPException(404,'Dispositivo no encontrado')
    item['evidence']=list_evidence(device_id); item['evaluation']=device_evaluation(item); return item
@app.post('/api/devices/{device_id}/evidence')
def create_evidence(device_id:int,body:EvidenceIn):
    """Registra una evidencia. Exige fuente para los niveles 0-4 y no la admite en los casos del capítulo 5 cargados como ejemplo."""
    item=get_device(device_id)
    if not item: raise HTTPException(404,'Dispositivo no encontrado')
    # La ficha de un caso del capítulo 5 describe la situación anterior al cese: no admite evidencias nuevas.
    if is_simulated(item): raise HTTPException(422,'Los casos del capítulo 5 son ejemplos y no admiten evidencias.')
    body.criterion = body.criterion.strip().upper()
    body.value = body.value.strip().upper()
    if body.criterion not in CRITERIA or body.value not in {'0', '1', '2', '3', '4', 'NE'}:
        raise HTTPException(422, 'Selecciona un criterio MRPS-IoT y un nivel entre 0 y 4 o NE.')
    # Trazabilidad: toda valoración numérica debe indicar de dónde procede la evidencia.
    if body.value != 'NE' and not (body.source_ref or '').strip():
        raise HTTPException(422, 'Indica la fuente (URL o referencia) que justifica este nivel.')
    i=add_evidence(device_id,body.model_dump()); return {'id':i,'evaluation':evaluate(list_evidence(device_id))}
@app.get('/api/devices/{device_id}/overview')
def overview(device_id: int):
    """Datos de la vista rápida de un dispositivo: estado del soporte y de las cinco dimensiones."""
    result = device_overview(device_id)
    if result is None:
        raise HTTPException(404, 'Dispositivo no encontrado')
    return result


@app.get('/api/devices/{device_id}/evaluation')
def evaluation(device_id:int):
    """Perfil MRPS-IoT del dispositivo: dimensiones, escenarios y cobertura."""
    item=get_device(device_id)
    if not item: raise HTTPException(404,'Dispositivo no encontrado')
    return device_evaluation(item)


def device_evaluation(item):
    """Perfil MRPS-IoT: con sus evidencias o, en un caso del capítulo 5, con los niveles de su ficha del capítulo 5."""
    if is_simulated(item):
        # El ejemplo no admite evidencias; se muestra la puntuación de su ficha del capítulo 5.
        result = evaluate(simulation_rows(item))
        result['simulated'] = True
        return result
    return evaluate(list_evidence(item['id']))
@app.get('/api/devices/{device_id}/nvd')
async def nvd(device_id:int):
    """Vulnerabilidades publicadas en la NVD para el fabricante y el modelo."""
    item=get_device(device_id)
    if not item: raise HTTPException(404,'Dispositivo no encontrado')
    terms=' '.join(x for x in [item.get('manufacturer'),item.get('model')] if x).strip()
    if len(terms)<3: raise HTTPException(400,'No hay fabricante/modelo suficiente para una búsqueda NVD fiable.')
    return {'query':terms,'results':await search_cves(terms)}


# ---------------------------------------------------------------------------
# Agente de IA (Claude): extracción de especificaciones y propuestas de evidencia
# ---------------------------------------------------------------------------
@app.post('/api/devices/{device_id}/agent')
async def run_agent(device_id: int, reuse: bool = False):
    """Estudia un dispositivo.

    Los casos del capítulo 5 muestran su ficha; los equipos reales se estudian con el agente de Claude.
    Con reuse=true se devuelve el último estudio si la identidad del dispositivo no ha cambiado.
    El estudio se guarda, pero ninguna propuesta cuenta hasta que la evaluadora la acepta.
    """
    async with study_lock:
        device = await asyncio.to_thread(get_device, device_id)
        if not device:
            raise HTTPException(404, 'Dispositivo no encontrado')
        identity = study_identity(device)
        if reuse:
            saved = await asyncio.to_thread(latest_run, device_id)
            if saved and saved["specs"].get("_identity") == identity:
                return saved
        key = simulation_key(device)
        try:
            if key:
                result = simulation_study(key)
            elif is_simulated(device):
                raise HTTPException(422, 'Este ejemplo no tiene ficha en el capítulo 5.')
            elif not (device.get('manufacturer') and device.get('model')):
                raise HTTPException(422, 'Falta la marca o el modelo. Completa la identificación para buscar su documentación.')
            else:
                result = await asyncio.to_thread(run_assessment, device)
        except HTTPException:
            raise
        except AgentNotConfigured as error:
            raise HTTPException(503, f'Añade tu clave en el archivo .env y reinicia la aplicación. {error}')
        except AgentIncomplete as error:
            raise HTTPException(502, str(error))
        except Exception as error:
            logger.exception("Fallo al ejecutar el agente")
            raise HTTPException(502, f'Claude no pudo completar el estudio. Revisa la clave y el acceso a búsqueda web ({type(error).__name__}).')
        current = await asyncio.to_thread(get_device, device_id)
        if not current or study_identity(current) != identity:
            raise HTTPException(409, 'La identificación cambió durante el estudio. Vuelve a seleccionar el dispositivo.')
        result["specs"]["_identity"] = identity
        await asyncio.to_thread(save_run, device_id, result)
        return await asyncio.to_thread(latest_run, device_id)


@app.get('/api/devices/{device_id}/agent')
def get_agent_run(device_id: int):
    """Devuelve el último estudio guardado del dispositivo, con sus propuestas."""
    if not get_device(device_id):
        raise HTTPException(404, 'Dispositivo no encontrado')
    return latest_run(device_id) or {'proposals': [], 'message': 'Este dispositivo aún no se ha analizado con el agente.'}


@app.post('/api/agent/proposals/{proposal_id}/{decision}')
def decide_proposal(proposal_id: int, decision: str):
    """Acepta o rechaza una propuesta del agente (revisión humana)."""
    if decision not in {'accept', 'reject'}:
        raise HTTPException(404, 'Acción no válida')
    row, status = decide(proposal_id, decision == 'accept')
    if status == 'not_found':
        raise HTTPException(404, 'Propuesta no encontrada')
    if status == 'simulated':
        raise HTTPException(409, 'Las propuestas de un caso del capítulo 5 no se pueden aceptar como evidencia.')
    if status == 'already_decided':
        raise HTTPException(409, 'La propuesta ya fue revisada')
    return {'proposal': row, 'evaluation': evaluate(list_evidence(row['device_id']))}



# ---------------------------------------------------------------------------
# Evaluación de referencia: niveles manuales para medir el acuerdo con el agente
# ---------------------------------------------------------------------------
@app.get('/api/devices/{device_id}/reference')
def get_reference(device_id: int):
    """Niveles de la evaluación de referencia de un dispositivo."""
    if not get_device(device_id):
        raise HTTPException(404, 'Dispositivo no encontrado')
    return reference.list_levels(device_id)


@app.put('/api/devices/{device_id}/reference')
def save_reference(device_id: int, body: ReferenceIn):
    """Registra un nivel de la evaluación manual de referencia, con fuente obligatoria para 0-4."""
    device = get_device(device_id)
    if not device:
        raise HTTPException(404, 'Dispositivo no encontrado')
    if is_simulated(device):
        raise HTTPException(422, 'Los casos del capítulo 5 cargados como ejemplo no forman parte de la evaluación de referencia.')
    criterion, value = body.criterion.strip().upper(), body.value.strip().upper()
    if criterion not in CRITERIA or value not in {'0', '1', '2', '3', '4', 'NE'}:
        raise HTTPException(422, 'Selecciona un criterio MRPS-IoT y un nivel entre 0 y 4 o NE.')
    source = (body.source_ref or '').strip()
    if value != 'NE' and not source:
        raise HTTPException(422, 'Indica la fuente (URL o referencia) que justifica este nivel.')
    reference.save_level(device_id, criterion, value, source or None, (body.note or '').strip() or None)
    return reference.list_levels(device_id)


@app.get('/api/reference/agreement')
def reference_agreement(blind_only: bool = False):
    """Acuerdo entre el agente y la referencia: cobertura, acuerdo exacto y ±1, kappa ponderada y coste."""
    return reference.agreement(blind_only)

# ---------------------------------------------------------------------------
# Alertas de obsolescencia
# ---------------------------------------------------------------------------
@app.get('/api/alerts')
def get_alerts(unread: bool = False):
    """Alertas de obsolescencia (opcionalmente, solo las no leídas)."""
    return list_alerts(unread_only=unread)


@app.post('/api/alerts/read')
def read_all_alerts():
    """Marca todas las alertas como leídas (botón «Marcar todas como leídas»)."""
    return {'updated': mark_read(), **list_alerts()}


@app.post('/api/alerts/{alert_id}/read')
def read_alert(alert_id: int):
    """Marca una alerta como leída (botón «Leída» de su fila)."""
    if not mark_read(alert_id):
        raise HTTPException(404, 'Alerta no encontrada')
    return list_alerts()


@app.post('/api/alerts/check')
async def check_alerts_now():
    """Ejecuta ahora la revisión completa: soporte, NVD (todos los dispositivos) y correo."""
    await asyncio.to_thread(review_support)
    devices = await asyncio.to_thread(devices_due_for_nvd, None, True)
    new_cves = await check_nvd_watch(devices) if NVD_WATCH else 0
    try:
        emailed = await asyncio.to_thread(send_pending_email)
    except Exception as error:
        logger.exception("No se pudo enviar el correo de alertas")
        emailed = 0
        return {'new_cves': new_cves, 'emailed': emailed, 'email_error': type(error).__name__, **list_alerts()}
    return {'new_cves': new_cves, 'emailed': emailed, **list_alerts()}


@app.post('/api/alerts/test-email')
async def test_email():
    """Envía un correo de prueba con la configuración SMTP del .env."""
    try:
        sent = await asyncio.to_thread(send_test_email)
    except Exception as error:
        raise HTTPException(502, f'No se pudo enviar el correo de prueba: {type(error).__name__}')
    if not sent:
        raise HTTPException(503, 'Configura el servidor SMTP en .env y guarda el destinatario en el panel.')
    return {'sent': True}


@app.post('/api/devices/{device_id}/agent/support-date')
def use_agent_support_date(device_id: int):
    """La evaluadora acepta la fecha de fin de soporte extraída por el agente y la pasa al seguimiento."""
    if not get_device(device_id):
        raise HTTPException(404, 'Dispositivo no encontrado')
    try:
        end_date, reference = agent_support_date(latest_run(device_id))
    except ValueError as error:
        raise HTTPException(422, str(error))
    save_support(device_id, end_date, reference)
    return support_snapshot()
