# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
from datetime import date, timedelta
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from app.db import init_db, upsert_device
from app.support import review_support, save_support, support_snapshot


class SupportTests(TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.database = Path(directory) / "inventory.db"
        self.enterContext(patch("app.db.DB_PATH", self.database))
        init_db()

    def test_new_installation_starts_without_support_records(self):
        upsert_device({"manufacturer": "Fabricante", "model": "Modelo", "source": "manual"})
        review_support()
        snapshot = support_snapshot()
        self.assertEqual([item["model"] for item in snapshot["records"]], ["Modelo"])
        self.assertEqual(snapshot["events"], [])

    def test_alert_boundaries_and_history(self):
        device = upsert_device({"manufacturer": "Demo", "model": "Nuevo", "source": "manual"})
        today = date.today()
        end_date = today + timedelta(days=91)
        self.assertTrue(save_support(device, end_date, "Fuente de prueba"))
        review_support(today + timedelta(days=1))
        review_support(end_date)
        review_support(end_date + timedelta(days=1))
        init_db()
        history = support_snapshot()["events"]
        self.assertEqual([event["status"] for event in history], ["ended", "ending", "active"])
        self.assertTrue(all(event["source_ref"] == "Fuente de prueba" for event in history))

    def test_manual_models_without_addresses_remain_distinct(self):
        first = {"manufacturer": "Marca", "model": "A", "source": "manual"}
        second = {"manufacturer": "Marca", "model": "B", "source": "manual"}
        first_id = upsert_device(first)
        self.assertNotEqual(first_id, upsert_device(second))
        self.assertEqual(first_id, upsert_device(first))

    def test_evidence_records_the_rubric_version(self):
        from app.db import add_evidence, list_evidence
        from app.scoring import RUBRIC_VERSION, evaluate

        device = upsert_device({"manufacturer": "Marca", "model": "C", "source": "manual"})
        add_evidence(device, {"criterion": "CF2", "value": "0", "source_type": "manual"})
        rows = list_evidence(device)
        self.assertEqual(rows[0]["rubric_version"], RUBRIC_VERSION)
        self.assertEqual(evaluate(rows)["score_100"], 0)
