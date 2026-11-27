# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Sistema de alertas de obsolescencia.

Vigila tres señales y las convierte en alertas:

1. Fin de soporte: el estado de un dispositivo pasa a "ending" (quedan 90 días o menos)
   o a "ended", o el fabricante cambia la fecha publicada.
2. Vulnerabilidades nuevas: una consulta periódica a la NVD devuelve un CVE que no
   aparecía en las consultas anteriores del mismo dispositivo.
3. Cambios en el estado de soporte publicado por el fabricante: llegan a través de
   las fuentes oficiales (support_sources.py) o de una fecha extraída por el agente
   y aceptada por la evaluadora, y se detectan como en el punto 1.

Las alertas se guardan en la base de datos, se muestran en el panel y, si hay un
servidor de correo configurado, se envían en un único correo de resumen.
"""
# logging: registrar en la consola los errores del envío de correo y de la NVD.
import logging
# os: leer la configuración del correo (variables MRPS_SMTP_*) del entorno.
import os
# smtplib: enviar las alertas por correo electrónico (protocolo SMTP).
import smtplib
# Fechas: calcular cuántos días faltan para el fin de soporte y fechar cada alerta en UTC.
from datetime import date, datetime, timezone
# EmailMessage: componer el correo de resumen de alertas.
from email.message import EmailMessage

# connection: abrir la base de datos SQLite de la aplicación.
from .db import connection

logger = logging.getLogger(__name__)

ALERT_SCHEMA = """
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    detail TEXT,
    source_ref TEXT,
    dedup_key TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    read_at TEXT,
    emailed_at TEXT
);
CREATE INDEX IF NOT EXISTS alerts_device ON alerts(device_id, id);
CREATE TABLE IF NOT EXISTS cve_watch (
    device_id INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    cve_id TEXT NOT NULL,
    first_seen TEXT NOT NULL,
    PRIMARY KEY (device_id, cve_id)
);
CREATE TABLE IF NOT EXISTS cve_watch_state (
    device_id INTEGER PRIMARY KEY REFERENCES devices(id) ON DELETE CASCADE,
    query TEXT NOT NULL,
    last_checked TEXT NOT NULL
);
"""

KINDS = {
    "support_ending": "Fin de soporte próximo",
    "support_ended": "Soporte finalizado",
    "support_changed": "Cambio en la fecha de fin de soporte",
    "new_cve": "Nueva vulnerabilidad publicada",
}


def _now():
    """Fecha y hora actuales en UTC, en formato ISO."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def create_alert(conn, device_id, kind, title, detail=None, source_ref=None, dedup_key=None):
    """Crea una alerta si no existe ya otra con la misma clave. Devuelve True si se creó."""
    key = dedup_key or f"{kind}:{device_id}:{title}"
    cur = conn.execute("""
        INSERT OR IGNORE INTO alerts (device_id, kind, title, detail, source_ref, dedup_key, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (device_id, kind, title, detail, source_ref, key, _now()))
    return cur.rowcount == 1


# ---------------------------------------------------------------------------
# 1 y 3. Señales de fin de soporte (se llaman desde support.review_records)
# ---------------------------------------------------------------------------
def alerts_from_support_change(conn, device_id, previous, current, model=None):
    """Genera las alertas que corresponden a un cambio de estado del soporte.

    previous y current son tuplas (estado, fecha_fin, fuente). previous es None la
    primera vez que se revisa el dispositivo.
    """
    status, end_date, source = current
    name = model or f"dispositivo {device_id}"
    if status == "ending":
        create_alert(conn, device_id, "support_ending",
                     f"{name}: el soporte termina el {end_date}",
                     "Quedan 90 días o menos para el fin de soporte publicado.",
                     source, f"support_ending:{device_id}:{end_date}")
    elif status == "ended":
        create_alert(conn, device_id, "support_ended",
                     f"{name}: el soporte terminó el {end_date}",
                     "El dispositivo ya no recibe soporte del fabricante. Revisa su evaluación MRPS-IoT.",
                     source, f"support_ended:{device_id}:{end_date}")
    if previous is not None and previous[1] and end_date and previous[1] != end_date:
        create_alert(conn, device_id, "support_changed",
                     f"{name}: la fecha de fin de soporte cambió de {previous[1]} a {end_date}",
                     "El fabricante (o la fuente registrada) publica ahora una fecha distinta.",
                     source, f"support_changed:{device_id}:{previous[1]}:{end_date}")


# ---------------------------------------------------------------------------
# 2. Vulnerabilidades nuevas en la NVD
# ---------------------------------------------------------------------------
def nvd_query(device):
    """Texto que se busca en la NVD: fabricante y modelo."""
    return " ".join(x for x in [device.get("manufacturer"), device.get("model")] if x).strip()


def devices_due_for_nvd(today=None, force=False):
    """Dispositivos con fabricante y modelo que no se han revisado hoy .

    Con force=True devuelve todos, aunque ya se hayan revisado hoy (revisión manual).
    """
    today = "9999-12-31" if force else (today or date.today()).isoformat()
    with connection() as conn:
        rows = conn.execute("""
            SELECT d.id, d.manufacturer, d.model
            FROM devices AS d
            LEFT JOIN cve_watch_state AS s ON s.device_id = d.id
            WHERE d.manufacturer IS NOT NULL AND d.model IS NOT NULL
              AND (s.last_checked IS NULL OR s.last_checked < ?)
            ORDER BY d.id
        """, (today,)).fetchall()
    return [dict(r) for r in rows if len(nvd_query(dict(r))) >= 3]


def record_cves(device, results, today=None):
    """Registra los CVE devueltos por la NVD y crea alertas para los nuevos.

    La primera consulta de un dispositivo (o la primera tras cambiar su fabricante o
    modelo) solo establece la línea base: no genera alertas, para no avisar de
    vulnerabilidades antiguas como si fueran nuevas. Devuelve la lista de CVE nuevos.
    """
    today = (today or date.today()).isoformat()
    query = nvd_query(device)
    new = []
    with connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        state = conn.execute("SELECT query FROM cve_watch_state WHERE device_id = ?", (device["id"],)).fetchone()
        baseline = state is None or state["query"] != query
        if baseline:
            conn.execute("DELETE FROM cve_watch WHERE device_id = ?", (device["id"],))
        for item in results:
            cve_id = item.get("id")
            if not cve_id:
                continue
            inserted = conn.execute(
                "INSERT OR IGNORE INTO cve_watch (device_id, cve_id, first_seen) VALUES (?, ?, ?)",
                (device["id"], cve_id, today)).rowcount == 1
            if inserted and not baseline:
                new.append(cve_id)
                description = (item.get("description") or "")[:300]
                create_alert(conn, device["id"], "new_cve",
                             f"{device.get('model')}: nueva vulnerabilidad {cve_id}",
                             f"Publicada el {(item.get('published') or '')[:10]}. {description}".strip(),
                             f"https://nvd.nist.gov/vuln/detail/{cve_id}",
                             f"new_cve:{device['id']}:{cve_id}")
        conn.execute("""
            INSERT INTO cve_watch_state (device_id, query, last_checked) VALUES (?, ?, ?)
            ON CONFLICT(device_id) DO UPDATE SET query = excluded.query, last_checked = excluded.last_checked
        """, (device["id"], query, today))
    return new


# ---------------------------------------------------------------------------
# Consulta y gestión de alertas
# ---------------------------------------------------------------------------
def list_alerts(unread_only=False, limit=200):
    """Alertas más recientes con el fabricante y el modelo de su dispositivo (opcionalmente, solo las no leídas)."""
    with connection() as conn:
        sql = """
            SELECT a.*, d.manufacturer, d.model FROM alerts AS a
            JOIN devices AS d ON d.id = a.device_id
            {where} ORDER BY a.id DESC LIMIT ?
        """.format(where="WHERE a.read_at IS NULL" if unread_only else "")
        rows = conn.execute(sql, (limit,)).fetchall()
        unread = conn.execute("SELECT COUNT(*) FROM alerts WHERE read_at IS NULL").fetchone()[0]
    return {"unread": unread, "alerts": [dict(r) for r in rows], "email": email_settings() is not None}


def mark_read(alert_id=None):
    """Marca una alerta (o todas, si alert_id es None) como leída. Devuelve cuántas cambió."""
    with connection() as conn:
        if alert_id is None:
            return conn.execute("UPDATE alerts SET read_at = ? WHERE read_at IS NULL", (_now(),)).rowcount
        return conn.execute("UPDATE alerts SET read_at = COALESCE(read_at, ?) WHERE id = ?",
                            (_now(), alert_id)).rowcount


# ---------------------------------------------------------------------------
# Envío por correo electrónico (opcional)
# ---------------------------------------------------------------------------
def email_settings():
    """Lee la configuración del correo del archivo .env (servidor SMTP y destinatario). Devuelve None si no está completa."""
    host = os.getenv("MRPS_SMTP_HOST")
    to = os.getenv("MRPS_ALERT_EMAIL_TO")
    if not (host and to):
        return None
    return {
        "host": host,
        "port": int(os.getenv("MRPS_SMTP_PORT", "587")),
        "user": os.getenv("MRPS_SMTP_USER") or None,
        "password": os.getenv("MRPS_SMTP_PASSWORD") or None,
        "sender": os.getenv("MRPS_SMTP_FROM") or os.getenv("MRPS_SMTP_USER") or to,
        "to": [a.strip() for a in to.split(",") if a.strip()],
        "starttls": os.getenv("MRPS_SMTP_STARTTLS", "1") != "0",
    }


def build_digest(alerts):
    """Compone un único correo de resumen con todas las alertas pendientes de enviar."""
    msg = EmailMessage()
    msg["Subject"] = f"MRPS-IoT Agent: {len(alerts)} alerta(s) de obsolescencia"
    lines = ["Se han generado las siguientes alertas:", ""]
    for a in alerts:
        lines.append(f"- [{KINDS.get(a['kind'], a['kind'])}] {a['title']}")
        if a.get("detail"):
            lines.append(f"  {a['detail']}")
        if a.get("source_ref"):
            lines.append(f"  Fuente: {a['source_ref']}")
    lines += ["", "Consulta el panel de MRPS-IoT Agent para revisar la evaluación de los dispositivos afectados."]
    msg.set_content("\n".join(lines))
    return msg


def send_pending_email(smtp_factory=smtplib.SMTP):
    """Envía en un único correo las alertas que aún no se han enviado.

    Devuelve el número de alertas enviadas (0 si no hay correo configurado o no hay
    alertas pendientes). Si el envío falla, las alertas quedan pendientes para el
    siguiente intento.
    """
    settings = email_settings()
    if settings is None:
        return 0
    with connection() as conn:
        pending = [dict(r) for r in conn.execute(
            "SELECT * FROM alerts WHERE emailed_at IS NULL ORDER BY id").fetchall()]
    if not pending:
        return 0
    msg = build_digest(pending)
    msg["From"] = settings["sender"]
    msg["To"] = ", ".join(settings["to"])
    with smtp_factory(settings["host"], settings["port"], timeout=20) as smtp:
        if settings["starttls"]:
            smtp.starttls()
        if settings["user"] and settings["password"]:
            smtp.login(settings["user"], settings["password"])
        smtp.send_message(msg)
    ids = [a["id"] for a in pending]
    with connection() as conn:
        conn.executemany("UPDATE alerts SET emailed_at = ? WHERE id = ?", [(_now(), i) for i in ids])
    return len(ids)


def send_test_email(smtp_factory=smtplib.SMTP):
    """Envía un correo de prueba con la configuración SMTP del .env. Devuelve False si no está configurada."""
    settings = email_settings()
    if settings is None:
        return False
    msg = EmailMessage()
    msg["Subject"] = "MRPS-IoT Agent: correo de prueba"
    msg["From"] = settings["sender"]
    msg["To"] = ", ".join(settings["to"])
    msg.set_content("La configuración de correo de MRPS-IoT Agent funciona correctamente.")
    with smtp_factory(settings["host"], settings["port"], timeout=20) as smtp:
        if settings["starttls"]:
            smtp.starttls()
        if settings["user"] and settings["password"]:
            smtp.login(settings["user"], settings["password"])
        smtp.send_message(msg)
    return True


# ---------------------------------------------------------------------------
# Fecha de fin de soporte extraída por el agente de IA
# ---------------------------------------------------------------------------
def agent_support_date(run):
    """Devuelve (fecha, referencia) a partir de la última ejecución del agente.

    Solo se acepta una fecha completa AAAA-MM-DD y, al menos, una fuente de las
    especificaciones que figure entre las URL obtenidas en la búsqueda. Lanza
    ValueError con un mensaje explicativo si no se cumplen esas condiciones.
    """
    from .llm.validation import normalize_url
    if not run:
        raise ValueError("Este dispositivo aún no se ha analizado con el agente.")
    raw = (run.get("specs") or {}).get("fin_de_soporte")
    if not raw:
        raise ValueError("El agente no encontró una fecha de fin de soporte.")
    try:
        end_date = date.fromisoformat(str(raw).strip())
    except ValueError:
        raise ValueError(f"La fecha propuesta ({raw}) no es una fecha completa AAAA-MM-DD.") from None
    retrieved = {normalize_url(u) for u in run.get("retrieved_urls", []) if normalize_url(u)}
    sources = [u for u in (run.get("specs") or {}).get("fuentes", []) if normalize_url(u) in retrieved]
    if not sources:
        raise ValueError("Ninguna fuente de la fecha figura entre los resultados de la búsqueda.")
    reference = f"Agente de IA ({run.get('model')}), revisado por la evaluadora · " + " ; ".join(sources[:3])
    return end_date, reference[:1000]
