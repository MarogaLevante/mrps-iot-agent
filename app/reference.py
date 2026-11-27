# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Evaluación manual de referencia y acuerdo con el agente de IA.

La evaluadora registra en el panel el nivel que asigna a cada criterio de un
dispositivo. Esos niveles NO puntúan en el marco: solo sirven para medir la
calidad de las propuestas del agente. Cada nivel guarda si se registró antes de
que existiera un estudio del agente para ese dispositivo (evaluación «a ciegas»).
Los estudios de los casos del capítulo 5 (modelo «ficha-capitulo-5») no se comparan.
"""
# defaultdict: contar las coincidencias por criterio.
from collections import defaultdict

# connection: abrir la base de datos SQLite.
from .db import connection

SCHEMA = """
CREATE TABLE IF NOT EXISTS reference_levels (
    device_id INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    criterion TEXT NOT NULL,
    value TEXT NOT NULL,
    source_ref TEXT,
    note TEXT,
    before_agent INTEGER NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (device_id, criterion)
);
"""

REAL_RUN = "SELECT 1 FROM agent_runs WHERE device_id = ? AND model != 'ficha-capitulo-5' LIMIT 1"


def save_level(device_id, criterion, value, source_ref=None, note=None):
    """Guarda (o sustituye) el nivel de referencia de un criterio."""
    with connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        before_agent = conn.execute(REAL_RUN, (device_id,)).fetchone() is None
        conn.execute("""
            INSERT INTO reference_levels (device_id, criterion, value, source_ref, note, before_agent)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(device_id, criterion) DO UPDATE SET value = excluded.value,
                source_ref = excluded.source_ref, note = excluded.note,
                before_agent = excluded.before_agent, updated_at = CURRENT_TIMESTAMP
        """, (device_id, criterion, value, source_ref, note, int(before_agent)))
    return before_agent


def list_levels(device_id):
    """Niveles de referencia de un dispositivo e indicación de si Claude ya lo ha estudiado."""
    with connection() as conn:
        rows = conn.execute(
            "SELECT * FROM reference_levels WHERE device_id = ? ORDER BY criterion", (device_id,)).fetchall()
        studied = conn.execute(REAL_RUN, (device_id,)).fetchone() is not None
    return {"levels": [dict(row, before_agent=bool(row["before_agent"])) for row in rows],
            "agent_studied": studied}


def weighted_kappa(pairs, k=5):
    """Kappa de Cohen con pesos cuadráticos para niveles 0..k-1."""
    if not pairs:
        return None
    n = len(pairs)
    observed = [[0] * k for _ in range(k)]
    for a, b in pairs:
        observed[a][b] += 1
    row = [sum(observed[i]) for i in range(k)]
    col = [sum(observed[i][j] for i in range(k)) for j in range(k)]
    num = den = 0.0
    for i in range(k):
        for j in range(k):
            weight = ((i - j) ** 2) / ((k - 1) ** 2)
            num += weight * observed[i][j]
            den += weight * row[i] * col[j] / n
    return None if den == 0 else 1 - num / den


def agreement(blind_only=False):
    """Compara la referencia con la ÚLTIMA ejecución real del agente de cada dispositivo."""
    with connection() as conn:
        rows = conn.execute("""
            SELECT g.device_id, g.criterion, g.value AS reference, g.before_agent,
                   p.value AS agent, p.proposed_value, p.source_url,
                   d.manufacturer, d.model, r.id AS run_id,
                   r.web_searches, r.input_tokens, r.output_tokens
            FROM reference_levels g
            JOIN devices d ON d.id = g.device_id
            JOIN agent_runs r ON r.rowid = (
                SELECT MAX(rowid) FROM agent_runs WHERE device_id = g.device_id AND model != 'ficha-capitulo-5')
            JOIN agent_proposals p ON p.run_id = r.id AND p.criterion = g.criterion
            ORDER BY g.device_id, g.criterion
        """).fetchall()
    if blind_only:
        rows = [row for row in rows if row["before_agent"]]
    total = proposed = exact = within1 = unsupported = discarded = 0
    pairs, disagreements, runs = [], [], {}
    per_criterion = defaultdict(lambda: [0, 0])
    for row in rows:
        total += 1
        runs[row["run_id"]] = row
        name = " ".join(x for x in (row["manufacturer"], row["model"]) if x) or f"#{row['device_id']}"
        discarded += row["proposed_value"] != "NE" and row["agent"] == "NE"
        if row["agent"] == "NE":
            continue
        proposed += 1
        if row["reference"] == "NE":
            unsupported += 1
        else:
            a, b = int(row["agent"]), int(row["reference"])
            pairs.append((a, b))
            exact += a == b
            within1 += abs(a - b) <= 1
            per_criterion[row["criterion"]][0] += a == b
            per_criterion[row["criterion"]][1] += 1
            if a == b:
                continue
        disagreements.append({"device_id": row["device_id"], "device": name, "criterion": row["criterion"],
                              "reference": row["reference"], "agent": row["agent"],
                              "source_url": row["source_url"]})
    share = lambda part, whole: round(100 * part / whole, 1) if whole else None
    mean = lambda field: round(sum(run[field] for run in runs.values()) / len(runs), 1) if runs else None
    kappa = weighted_kappa(pairs)
    return {
        "devices": len(runs), "compared": total, "with_both_levels": len(pairs),
        "not_blind": sum(not row["before_agent"] for row in rows),
        "agent_coverage": share(proposed, total),
        "exact": share(exact, len(pairs)), "within_one": share(within1, len(pairs)),
        "weighted_kappa": None if kappa is None else round(kappa, 3),
        "unsupported_levels": unsupported, "discarded_by_source": discarded,
        "mean_web_searches": mean("web_searches"),
        "mean_input_tokens": mean("input_tokens"), "mean_output_tokens": mean("output_tokens"),
        "per_criterion": [{"criterion": code, "exact": ok, "compared": n}
                          for code, (ok, n) in sorted(per_criterion.items())],
        "disagreements": disagreements,
    }
