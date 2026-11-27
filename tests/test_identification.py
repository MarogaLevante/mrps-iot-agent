# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Pruebas de identificación, etiquetas de resultado y fuente obligatoria de las evidencias."""
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.identification import normalize
from app.scoring import evaluate


class IdentificationTests(TestCase):
    def test_homekit_service_and_model_do_not_imply_apple_manufacturer(self):
        raw = {"service_type": "_hap._tcp.local.", "source": "mdns",
               "properties": {"md": "Lampara X"}}
        device = normalize(raw)
        self.assertEqual(device["model"], "Lampara X")
        self.assertIsNone(device["manufacturer"])

    def test_hostname_and_ip_do_not_identify_a_printer(self):
        raw = {"service_type": "_ipp._tcp.local.", "source": "mdns",
               "hostname": "BRW44F79FE83A8A.local", "ip": "192.0.2.20",
               "properties": {"ty": "Brother HL-L2350DW"}}
        device = normalize(raw)
        self.assertEqual(device["device_type"], "printer")
        self.assertIsNone(device["manufacturer"])
        self.assertIsNone(device["model"])

    def test_printer_uses_announced_txt_fields_for_multiple_brands(self):
        for manufacturer, model in [("Brother", "HL-L2350DW"), ("Canon", "TS6350")]:
            with self.subTest(manufacturer=manufacturer):
                raw = {"service_type": "_ipps._tcp.local.", "source": "mdns",
                       "hostname": "BRW44F79FE83A8A.local", "ip": "192.0.2.20",
                       "properties": {"USB_MFG": manufacturer, "usb_mdl": model}}
                device = normalize(raw)
                self.assertEqual((device["manufacturer"], device["model"]), (manufacturer, model))

    def test_printer_model_can_come_from_ty_with_announced_manufacturer(self):
        raw = {"service_type": "_ipp._tcp.local.", "source": "mdns",
               "properties": {"usb_mfg": "Hewlett Packard", "ty": "Hewlett Packard LaserJet 400"}}
        self.assertEqual(normalize(raw)["model"], "LaserJet 400")

    def test_rescan_replaces_previous_guess_and_keeps_richest_announcement(self):
        import asyncio
        from app.agent import MRPSAgent
        from app.db import get_device, init_db, upsert_device

        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("app.db.DB_PATH", Path(directory) / "test.db"))
        init_db()
        base = {"source": "mdns", "hostname": "BRW44F79FE83A8A.local", "ip": "192.0.2.20"}
        device_id = upsert_device(dict(base, manufacturer="Brother", model="Legacy", confidence=.75))
        sparse = dict(base, service_type="_http._tcp.local.")
        rich = dict(base, service_type="_ipp._tcp.local.",
                    properties={"usb_mfg": "Canon", "usb_mdl": "TS6350"})
        with patch("app.agent.discover_mdns", side_effect=[[sparse], [rich, sparse]]), \
             patch("app.agent.discover_ssdp", return_value=[]):
            asyncio.run(MRPSAgent().discover())
            device = get_device(device_id)
            self.assertEqual((device["manufacturer"], device["model"]), (None, None))
            found = asyncio.run(MRPSAgent().discover())
            self.assertEqual([device["id"] for device in found], [device_id])
            device = get_device(device_id)
            self.assertEqual((device["manufacturer"], device["model"]), ("Canon", "TS6350"))


class LabelTests(TestCase):
    def test_low_coverage_is_provisional(self):
        result = evaluate([{"criterion": "CF1", "value": "4"}])
        self.assertEqual(result["label"], "Provisional (evidencia insuficiente)")
        self.assertTrue(result["provisional"])

    def test_enough_coverage_gets_category(self):
        rows = [{"criterion": f"{g}{i}", "value": "4"} for g in ("CF", "IT", "CS") for i in range(1, 5)]
        self.assertEqual(evaluate(rows)["label"], "Alta")


class EvidenceSourceTests(TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("app.db.DB_PATH", Path(directory) / "test.db"))
        from app.db import init_db
        from app.main import app
        init_db()
        self.client = TestClient(app)  # sin "with": no arranca la monitorización periódica
        self.device = self.client.post("/api/devices/manual", json={"manufacturer": "Demo", "model": "X"}).json()["id"]

    def test_numeric_level_requires_source(self):
        response = self.client.post(f"/api/devices/{self.device}/evidence", json={"criterion": "CF1", "value": "3"})
        self.assertEqual(response.status_code, 422)

    def test_numeric_level_with_source_is_saved(self):
        response = self.client.post(f"/api/devices/{self.device}/evidence",
                                    json={"criterion": "CF1", "value": "3", "source_ref": "Prueba de desconexión 11-11-2026"})
        self.assertEqual(response.status_code, 200)

    def test_ne_does_not_require_source(self):
        response = self.client.post(f"/api/devices/{self.device}/evidence", json={"criterion": "CF1", "value": "NE"})
        self.assertEqual(response.status_code, 200)
