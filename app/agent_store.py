# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Almacenamiento de las ejecuciones del agente y de sus propuestas.

Las propuestas del agente NO entran directamente en la evaluación: quedan pendientes
hasta que una persona las acepta (o las rechaza). Al aceptarlas se convierten en
evidencias normales del marco, con tipo de fuente 'agente-ia'.
"""
# json: guardar en SQLite como texto las especificaciones y las búsquedas del agente.
import json
# uuid: generar un identificador único para cada ejecución del agente.
import uuid

# add_evidence guarda una propuesta aceptada como evidencia; connection abre la base de datos.
from .db import add_evidence, connection

AGENT_SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_runs (
    id TEXT PRIMARY KEY,
    device_id INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    model TEXT NOT NULL,
    identified_as TEXT,
    specs_json TEXT NOT NULL,
    retrieved_urls_json TEXT NOT NULL,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    web_searches INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS agent_proposals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES agent_runs(id) ON DELETE CASCADE,
    device_id INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    criterion TEXT NOT NULL,
    proposed_value TEXT NOT NULL,
    value TEXT NOT NULL,
    justification TEXT,
    source_url TEXT,
    excerpt TEXT,
    confidence REAL NOT NULL DEFAULT 0.5,
    verified INTEGER NOT NULL DEFAULT 0,
    note TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    decided_at TEXT
);
CREATE INDEX IF NOT EXISTS agent_proposals_device ON agent_proposals(device_id, run_id);
"""


def save_run(device_id, result):
    """Guarda una ejecución completa y devuelve su identificador."""
    run_id = uuid.uuid4().hex
    usage = result.get("usage", {})
    with connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("""
            INSERT INTO agent_runs (id, device_id, model, identified_as, specs_json, retrieved_urls_json,
                                    input_tokens, output_tokens, web_searches)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (run_id, device_id, result["model"], result.get("identified_as"),
              json.dumps(result.get("specs", {}), ensure_ascii=False),
              json.dumps(result.get("retrieved_urls", []), ensure_ascii=False),
              usage.get("input_tokens", 0), usage.get("output_tokens", 0), usage.get("web_searches", 0)))
        for p in result["proposals"]:
            conn.execute("""
                INSERT INTO agent_proposals (run_id, device_id, criterion, proposed_value, value, justification,
                                             source_url, excerpt, confidence, verified, note)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (run_id, device_id, p["criterion"], p["proposed_value"], p["value"], p["justification"],
                  p["source_url"], p["excerpt"], p["confidence"], int(p["verified"]), p["note"]))
    return run_id


def latest_run(device_id):
    """Última ejecución del agente para un dispositivo, con sus propuestas."""
    with connection() as conn:
        run = conn.execute(
            "SELECT * FROM agent_runs WHERE device_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
            (device_id,)).fetchone()
        if not run:
            return None
        proposals = conn.execute(
            "SELECT * FROM agent_proposals WHERE run_id = ? ORDER BY id", (run["id"],)).fetchall()
    data = dict(run)
    data["specs"] = json.loads(data.pop("specs_json"))
    data["retrieved_urls"] = json.loads(data.pop("retrieved_urls_json"))
    data["proposals"] = [dict(p, verified=bool(p["verified"])) for p in proposals]
    return data


def decide(proposal_id, accept):
    """Acepta o rechaza una propuesta pendiente. Al aceptarla se crea la evidencia."""
    with connection() as conn:
        row = conn.execute("""
            SELECT p.*, r.model FROM agent_proposals p JOIN agent_runs r ON r.id = p.run_id WHERE p.id = ?
        """, (proposal_id,)).fetchone()
        if not row:
            return None, "not_found"
        if row["model"] == "ficha-capitulo-5":
            return dict(row), "simulated"
        if row["status"] != "pending":
            return dict(row), "already_decided"
        conn.execute("UPDATE agent_proposals SET status = ?, decided_at = CURRENT_TIMESTAMP WHERE id = ?",
                     ("accepted" if accept else "rejected", proposal_id))
    row = dict(row)
    if accept:
        note = f"Propuesta del agente IA ({row['model']}) aceptada tras revisión. {row['justification'] or ''}"
        if row["excerpt"]:
            note += f" Cita: «{row['excerpt']}»"
        add_evidence(row["device_id"], {
            "criterion": row["criterion"], "value": row["value"], "source_type": "agente-ia",
            "source_ref": row["source_url"], "note": note.strip(), "confidence": row["confidence"],
        })
    row["status"] = "accepted" if accept else "rejected"
    return row, "ok"

