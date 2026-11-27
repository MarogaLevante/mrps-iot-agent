# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Base de datos SQLite.

Define las tablas principales (dispositivos, evidencias y seguimiento del soporte) y sus
operaciones básicas. Cada módulo añade sus propias tablas: agente de IA, alertas y
evaluación de referencia.
"""
# sqlite3: base de datos local en un único archivo (mrps_iot.db), incluida en Python.
import sqlite3
# contextmanager: abrir y cerrar la conexión a la base de datos con un bloque «with».
from contextlib import contextmanager
# DB_PATH: ruta del archivo de la base de datos.
from .config import DB_PATH
# RUBRIC_VERSION: versión de la rúbrica con la que se guarda cada evidencia.
from .scoring import RUBRIC_VERSION

SCHEMA = '''
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS devices (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ip TEXT, hostname TEXT, manufacturer TEXT, model TEXT, device_type TEXT,
  source TEXT NOT NULL, confidence REAL NOT NULL DEFAULT 0.0,
  raw_identity TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS evidence (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  device_id INTEGER NOT NULL,
  criterion TEXT NOT NULL,
  value TEXT NOT NULL,
  source_type TEXT NOT NULL,
  source_ref TEXT,
  note TEXT,
  confidence REAL NOT NULL DEFAULT 0.5,
  rubric_version TEXT NOT NULL,
  observed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY(device_id) REFERENCES devices(id) ON DELETE CASCADE
);
'''

SCHEMA += """
CREATE TABLE IF NOT EXISTS support_records (
    device_id INTEGER PRIMARY KEY REFERENCES devices(id) ON DELETE CASCADE,
    end_date TEXT,
    source_ref TEXT NOT NULL,
    checked_on TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS support_subscriptions (
    device_id INTEGER PRIMARY KEY REFERENCES devices(id) ON DELETE CASCADE,
    last_attempt TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS support_events (
    id INTEGER PRIMARY KEY,
    device_id INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    status TEXT NOT NULL,
    end_date TEXT,
    source_ref TEXT NOT NULL,
    checked_on TEXT NOT NULL,
    detected_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS support_events_device ON support_events(device_id, id);
"""

def init_db():
    """Crea todas las tablas que falten. Se ejecuta al arrancar la aplicación."""
    from .agent_store import AGENT_SCHEMA  # tablas del agente de IA
    from .alerts import ALERT_SCHEMA  # tablas del sistema de alertas
    from .reference import SCHEMA as REFERENCE_SCHEMA  # evaluación de referencia (capítulo 7)
    with connection() as conn:
        conn.executescript(SCHEMA + AGENT_SCHEMA + ALERT_SCHEMA + REFERENCE_SCHEMA)

@contextmanager
def connection():
    """Abre una conexión con las claves foráneas activas; confirma los cambios y la cierra siempre."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def upsert_device(d):
    """Inserta o actualiza un dispositivo y devuelve su id.

    Los añadidos a mano sin IP se reconocen por fabricante y modelo; los descubiertos, por IP y
    nombre de equipo. Un anuncio mDNS nuevo sustituye la identificación anterior del mismo
    equipo; en los demás casos solo se completan los datos que faltaban.
    """
    with connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if d.get('source') == 'manual' and not (d.get('ip') or d.get('hostname')):
            row = conn.execute("""
                SELECT id FROM devices WHERE source = 'manual' AND COALESCE(ip, '') = ''
                AND COALESCE(hostname, '') = '' AND manufacturer IS ? AND model IS ?
            """, (d.get('manufacturer'), d.get('model'))).fetchone()
        else:
            row = conn.execute("SELECT id, source FROM devices WHERE COALESCE(ip,'')=? AND COALESCE(hostname,'')=?", (d.get('ip') or '', d.get('hostname') or '')).fetchone()
        if row and d.get("source") == "mdns" and row["source"] == "mdns":
            conn.execute(
                """UPDATE devices SET manufacturer=?, model=?, device_type=?, confidence=?,
                   raw_identity=?, updated_at=CURRENT_TIMESTAMP WHERE id=?""",
                (d["manufacturer"], d["model"], d["device_type"], d["confidence"],
                 d["raw_identity"], row["id"]),
            )
            return int(row["id"])
        if row:
            conn.execute('''UPDATE devices SET manufacturer=COALESCE(?,manufacturer), model=COALESCE(?,model), device_type=COALESCE(?,device_type), source=?, confidence=MAX(confidence,?), raw_identity=COALESCE(?,raw_identity), updated_at=CURRENT_TIMESTAMP WHERE id=?''', (d.get('manufacturer'), d.get('model'), d.get('device_type'), d.get('source','unknown'), float(d.get('confidence',0)), d.get('raw_identity'), row['id']))
            return int(row['id'])
        cur = conn.execute('''INSERT INTO devices (ip,hostname,manufacturer,model,device_type,source,confidence,raw_identity) VALUES (?,?,?,?,?,?,?,?)''', (d.get('ip'), d.get('hostname'), d.get('manufacturer'), d.get('model'), d.get('device_type'), d.get('source','unknown'), float(d.get('confidence',0)), d.get('raw_identity')))
        return int(cur.lastrowid)

def list_devices():
    """Todos los dispositivos registrados, del más reciente al más antiguo."""
    with connection() as conn:
        return [dict(r) for r in conn.execute('SELECT * FROM devices ORDER BY id DESC').fetchall()]

def get_device(device_id):
    """Un dispositivo por su id, o None si no existe."""
    with connection() as conn:
        row = conn.execute('SELECT * FROM devices WHERE id=?',(device_id,)).fetchone()
        return dict(row) if row else None

def add_evidence(device_id, e):
    """Registra una evidencia (criterio, nivel y fuente) con la versión vigente de la rúbrica."""
    with connection() as conn:
        cur = conn.execute('''INSERT INTO evidence (device_id,criterion,value,source_type,source_ref,note,confidence,rubric_version) VALUES (?,?,?,?,?,?,?,?)''', (device_id,e['criterion'],e['value'],e['source_type'],e.get('source_ref'),e.get('note'),float(e.get('confidence',0.5)),RUBRIC_VERSION))
        return int(cur.lastrowid)

def list_evidence(device_id):
    """Evidencias de un dispositivo en orden de registro (la última de cada criterio es la que cuenta)."""
    with connection() as conn:
        return [dict(r) for r in conn.execute('SELECT * FROM evidence WHERE device_id=? ORDER BY id',(device_id,)).fetchall()]
