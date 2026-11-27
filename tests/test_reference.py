# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Pruebas de la evaluación de referencia y del acuerdo con el agente."""
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.agent_store import save_run
from app.framework import CRITERIA
from app.reference import weighted_kappa

URL = "https://www.ejemplo-fabricante.com/manual"


def run(levels, model="claude-prueba"):
    """Ejecución del agente con el nivel indicado por criterio (el resto, NE)."""
    proposals = [{"criterion": code, "proposed_value": levels.get(code, "NE"), "value": levels.get(code, "NE"),
                  "justification": "", "source_url": URL, "excerpt": "cita", "confidence": 0.8,
                  "verified": True, "note": None} for code in CRITERIA]
    return {"model": model, "specs": {}, "retrieved_urls": [URL], "proposals": proposals,
            "usage": {"input_tokens": 1000, "output_tokens": 200, "web_searches": 4}}


class ReferenceTests(TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("app.db.DB_PATH", Path(directory) / "test.db"))
        from app.db import init_db
        from app.main import app
        init_db()
        self.client = TestClient(app)
        self.device = self.client.post("/api/devices/manual", json={"manufacturer": "Demo", "model": "X"}).json()["id"]

    def put(self, criterion, value, source=URL, device=None):
        return self.client.put(f"/api/devices/{device or self.device}/reference",
                               json={"criterion": criterion, "value": value, "source_ref": source})

    def test_kappa_is_one_for_perfect_agreement_and_none_without_pairs(self):
        self.assertEqual(weighted_kappa([(0, 0), (2, 2), (4, 4)]), 1)
        self.assertIsNone(weighted_kappa([]))

    def test_numeric_level_requires_source_but_ne_does_not(self):
        self.assertEqual(self.put("CF1", "3", source=None).status_code, 422)
        self.assertEqual(self.put("CF1", "NE", source=None).status_code, 200)

    def test_reference_does_not_count_as_evidence(self):
        self.put("CF1", "4")
        self.assertEqual(self.client.get(f"/api/devices/{self.device}").json()["evidence"], [])

    def test_saving_again_replaces_the_level(self):
        self.put("CF1", "1")
        levels = self.put("CF1", "3").json()["levels"]
        self.assertEqual([(level["criterion"], level["value"]) for level in levels], [("CF1", "3")])

    def test_levels_saved_after_the_agent_are_flagged(self):
        self.assertTrue(self.put("CF1", "4").json()["levels"][0]["before_agent"])
        save_run(self.device, run({"CF1": "4"}))
        data = self.put("CF2", "2").json()
        self.assertTrue(data["agent_studied"])
        self.assertEqual({level["criterion"]: level["before_agent"] for level in data["levels"]},
                         {"CF1": True, "CF2": False})
        self.assertEqual(self.client.get("/api/reference/agreement").json()["not_blind"], 1)
        self.assertEqual(self.client.get("/api/reference/agreement?blind_only=true").json()["compared"], 1)

    def test_agreement_metrics(self):
        for criterion, value in [("CF1", "4"), ("CF2", "2"), ("CF3", "0"), ("CF4", "NE"), ("IT1", "3")]:
            self.put(criterion, value)
        save_run(self.device, run({"CF1": "4", "CF2": "3", "CF3": "4", "CF4": "1"}))
        data = self.client.get("/api/reference/agreement").json()
        self.assertEqual((data["devices"], data["compared"], data["with_both_levels"]), (1, 5, 3))
        self.assertEqual(data["agent_coverage"], 80.0)
        self.assertEqual((data["exact"], data["within_one"]), (33.3, 66.7))
        self.assertEqual(data["unsupported_levels"], 1)
        self.assertEqual(data["mean_web_searches"], 4)
        self.assertEqual({(item["criterion"], item["reference"], item["agent"]) for item in data["disagreements"]},
                         {("CF2", "2", "3"), ("CF3", "0", "4"), ("CF4", "NE", "1")})

    def test_only_the_latest_real_run_is_compared(self):
        self.put("CF1", "4")
        save_run(self.device, run({"CF1": "0"}))
        save_run(self.device, run({"CF1": "4"}))
        save_run(self.device, run({"CF1": "1"}, model="ficha-capitulo-5"))
        self.assertEqual(self.client.get("/api/reference/agreement").json()["exact"], 100.0)

    def test_simulated_devices_are_rejected(self):
        from app.db import upsert_device
        simulated = upsert_device({"source": "mdns", "hostname": "mrps-demo-dropcam-pro.local", "manufacturer": "Google Nest",
                                   "model": "Dropcam Pro", "ip": "192.0.2.9",
                                   "raw_identity": '{"properties": {"simulated": "true", "perfil": "dropcam-pro"}}'})
        self.assertEqual(self.put("CF1", "4", device=simulated).status_code, 422)


class ReferenceSetTest(TestCase):
    """El conjunto de referencia tiene veinte modelos distintos y se registra sin duplicados."""

    def test_register_twenty_without_duplicates(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from app.conjunto_referencia import REFERENCE_SET, register
        self.assertEqual(len(set(REFERENCE_SET)), 20)
        with tempfile.TemporaryDirectory() as folder, patch("app.db.DB_PATH", Path(folder) / "r.db"):
            first = register()
            self.assertEqual(first, register())
            self.assertEqual(len(set(first)), 20)
