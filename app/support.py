# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Seguimiento del fin de soporte.

Guarda la fecha publicada de cada dispositivo con su fuente, calcula su estado (vigente,
próximo a terminar a 90 días o menos, finalizado o desconocido) y registra cada cambio en
un historial, del que salen las alertas de soporte.
"""
# Fechas: comparar el fin de soporte con el día de hoy y fechar cada registro.
from datetime import date, datetime, timezone

# alerts_from_support_change: genera alertas cuando cambia el estado del soporte.
from .alerts import alerts_from_support_change
# connection: abrir la base de datos SQLite.
from .db import connection

NOTICE_DAYS = 90




def support_status(end_date, today):
    """Estado del soporte: active, ending (90 días o menos), ended o unknown (sin fecha)."""
    if end_date is None:
        return "unknown"
    days_left = (date.fromisoformat(end_date) - today).days
    if days_left < 0:
        return "ended"
    return "ending" if days_left <= NOTICE_DAYS else "active"


def review_records(conn, today):
    """Recalcula el estado de cada dispositivo y anota en el historial los cambios de estado, fecha o fuente."""
    records = conn.execute("""
        SELECT r.*, d.model AS model, e.status AS previous_status, e.end_date AS previous_date,
               e.source_ref AS previous_source, e.id AS previous_event
        FROM support_records AS r
        JOIN devices AS d ON d.id = r.device_id
        LEFT JOIN support_events AS e ON e.id = (
            SELECT MAX(id) FROM support_events WHERE device_id = r.device_id
        )
    """).fetchall()
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for record in records:
        status = support_status(record["end_date"], today)
        previous = (record["previous_status"], record["previous_date"], record["previous_source"])
        current = (status, record["end_date"], record["source_ref"])
        if record["previous_event"] is None or current != previous:
            conn.execute("""
                INSERT INTO support_events
                    (device_id, status, end_date, source_ref, checked_on, detected_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (record["device_id"], *current, record["checked_on"], timestamp))
            # Cada cambio de estado o de fecha puede generar una alerta.
            alerts_from_support_change(
                conn, record["device_id"],
                None if record["previous_event"] is None else previous, current, record["model"])


def review_support(today=None):
    """Revisión completa del soporte (se ejecuta al arrancar y cada hora)."""
    with connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        review_records(conn, today or date.today())


def save_support(device_id, end_date, source_ref, mode="manual"):
    """Guarda la fecha de fin de soporte y su fuente.

    mode indica el origen: manual (la evaluadora), official (consulta a la fuente oficial) o
    refresh (revisión diaria automática de esa fuente).
    """
    today = date.today()
    with connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if not conn.execute("SELECT 1 FROM devices WHERE id = ?", (device_id,)).fetchone():
            return False
        if mode == "refresh" and not conn.execute(
            "SELECT 1 FROM support_subscriptions WHERE device_id = ?", (device_id,)
        ).fetchone():
            return False
        if mode == "official":
            conn.execute("""
                INSERT INTO support_subscriptions (device_id, last_attempt) VALUES (?, ?)
                ON CONFLICT(device_id) DO UPDATE SET last_attempt = excluded.last_attempt
            """, (device_id, today.isoformat()))
        elif mode == "manual":
            conn.execute("DELETE FROM support_subscriptions WHERE device_id = ?", (device_id,))
        conn.execute("""
            INSERT INTO support_records (device_id, end_date, source_ref, checked_on)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(device_id) DO UPDATE SET
                end_date = excluded.end_date, source_ref = excluded.source_ref,
                checked_on = excluded.checked_on
        """, (device_id, end_date.isoformat() if end_date else None, source_ref, today.isoformat()))
        review_records(conn, today)
    return True


def claim_due_sources():
    """Dispositivos con fuente oficial que aún no se han consultado hoy; marca el intento."""
    today = date.today().isoformat()
    with connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        devices = conn.execute("""
            SELECT d.id, d.manufacturer, d.model
            FROM support_subscriptions AS s JOIN devices AS d ON d.id = s.device_id
            WHERE s.last_attempt < ?
        """, (today,)).fetchall()
        conn.execute("UPDATE support_subscriptions SET last_attempt = ? WHERE last_attempt < ?", (today, today))
        return [dict(device) for device in devices]


def support_snapshot():
    """Estado del seguimiento de todos los dispositivos y su historial, para el panel."""
    with connection() as conn:
        conn.execute("BEGIN")
        records = conn.execute("""
            SELECT d.id AS device_id, d.manufacturer, d.model, d.hostname,
                   d.source AS device_source, d.raw_identity, r.end_date, r.source_ref, r.checked_on, e.status,
                   s.last_attempt AS official_last_attempt
            FROM devices AS d
            LEFT JOIN support_records AS r ON r.device_id = d.id
            LEFT JOIN support_subscriptions AS s ON s.device_id = d.id
            LEFT JOIN support_events AS e ON e.id = (
                SELECT MAX(id) FROM support_events WHERE device_id = d.id
            )
            ORDER BY d.id
        """).fetchall()
        events = conn.execute("""
            SELECT e.*, d.model, d.source AS device_source
            FROM support_events AS e
            JOIN devices AS d ON d.id = e.device_id
            ORDER BY e.id DESC
        """).fetchall()
    from .device_study import is_simulated  # import local para evitar una importación circular
    rows = []
    for row in records:
        item = dict(row)
        item["simulated"] = is_simulated({"source": item["device_source"], "raw_identity": item.pop("raw_identity")})
        rows.append(item)
    return {
        "notice_days": NOTICE_DAYS,
        "records": rows,
        "events": [dict(row) for row in events],
    }
