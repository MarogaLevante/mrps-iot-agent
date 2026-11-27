# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Pruebas de los casos del capítulo 5 (ejemplos), de la identificación del Hue y de la vista rápida."""
import json
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.casos import PROFILES, SOURCES
from app.discovery.ssdp import _local_url
from app.framework import CRITERIA
from app.identification import normalize

HUE_SSDP = {"ip": "192.168.1.20", "hostname": None, "source": "ssdp",
            "server": "Linux/3.14.0 UPnP/1.0 IpBridge/1.x", "st": ["upnp:rootdevice"],
            "properties": {"manufacturer": "Royal Philips Electronics", "modelName": "Philips hue bridge 2012",
                           "modelNumber": "BSB001"}}


class ProfileTests(TestCase):
    """Las fichas reproducen la matriz de la Tabla 13 con fuentes de la Tabla 12."""

    def test_profiles_reproduce_the_chapter_5_matrix(self):
        expected = {"hue-bridge-v1": 6, "nest-termostato-2g": 6, "dropcam-pro": 5, "nest-secure": 2, "insteon-hub2": 5}
        self.assertEqual({key: len(p.levels) for key, p in PROFILES.items()}, expected)
        for profile in PROFILES.values():
            self.assertTrue(set(profile.levels) <= set(CRITERIA))
            self.assertTrue(all(level.source in SOURCES for level in profile.levels.values()))
            self.assertTrue(all(f.source in SOURCES for f in profile.functions))
            self.assertEqual(sum(f.kind == "principal" for f in profile.functions), 1)

    def test_scores_match_table_14(self):
        from app.device_study import simulation_rows
        from app.scoring import evaluate
        expected = {"hue-bridge-v1": 75.0, "nest-termostato-2g": 70.8, "dropcam-pro": 37.5,
                    "nest-secure": 62.5, "insteon-hub2": 45.8}
        for key, score in expected.items():
            profile = PROFILES[key]
            device = {"manufacturer": profile.manufacturer, "model": profile.model,
                      "raw_identity": json.dumps({"properties": {"simulated": "true", "perfil": key}})}
            self.assertAlmostEqual(evaluate(simulation_rows(device))["score_100"], score, places=1, msg=key)

    def test_real_device_has_no_profile_rows(self):
        from app.device_study import simulation_rows
        self.assertEqual(simulation_rows({"manufacturer": "Brother", "model": "DCP-L2660DW"}), [])


class IdentificationTests(TestCase):
    """Identificación real de puentes Philips Hue por SSDP/UPnP y mDNS."""

    def test_hue_bridge_v1_is_identified_from_its_upnp_description(self):
        device = normalize(HUE_SSDP)
        self.assertEqual((device["manufacturer"], device["model"], device["device_type"]),
                         ("Signify / Philips Hue", "Hue Bridge v1 (BSB001)", "smart-lighting"))

    def test_hue_server_header_without_description_identifies_only_the_maker(self):
        device = normalize({**HUE_SSDP, "properties": {}})
        self.assertEqual((device["manufacturer"], device["model"]), ("Signify / Philips Hue", None))

    def test_hue_mdns_announcement_uses_modelid(self):
        raw = {"ip": "192.168.1.21", "hostname": "Philips-hue.local", "service_type": "_hue._tcp.local.",
               "source": "mdns", "properties": {"bridgeid": "001788FFFE000002", "modelid": "BSB002"}}
        device = normalize(raw)
        self.assertEqual((device["manufacturer"], device["model"]), ("Signify / Philips Hue", "Hue Bridge v2 (BSB002)"))

    def test_upnp_description_is_read_only_from_the_same_private_host(self):
        self.assertTrue(_local_url("http://192.168.1.20:80/description.xml", "192.168.1.20"))
        self.assertIsNone(_local_url("http://192.168.1.99/description.xml", "192.168.1.20"))
        self.assertIsNone(_local_url("http://8.8.8.8/description.xml", "8.8.8.8"))
        self.assertIsNone(_local_url("https://192.168.1.20/description.xml", "192.168.1.20"))


class Base(TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("app.db.DB_PATH", Path(directory) / "test.db"))
        from app.db import init_db
        from app.main import app
        init_db()
        self.client = TestClient(app)


class ExampleTests(Base):
    """Los cinco ejemplos se cargan una vez, ya estudiados con su ficha y sin Claude."""

    def test_examples_load_once_with_their_chapter_5_study(self):
        from app.agent_store import latest_run
        from app.db import list_devices
        from app.device_study import is_simulated, simulation_key
        from app.ejemplos import load_examples
        self.assertEqual(load_examples(), load_examples())
        devices = list_devices()
        self.assertEqual(len(devices), 5)
        for device in devices:
            self.assertTrue(is_simulated(device) and simulation_key(device))
            run = latest_run(device["id"])
            self.assertEqual(run["model"], "ficha-capitulo-5")
            key = simulation_key(device)
            levels = {p["criterion"]: p["value"] for p in run["proposals"] if p["value"] != "NE"}
            self.assertEqual(levels, {c: lv.value for c, lv in PROFILES[key].levels.items()})

    def test_examples_do_not_accept_evidence_or_reference(self):
        from app.ejemplos import load_examples
        device = load_examples()[0]
        response = self.client.post(f"/api/devices/{device}/evidence",
                                    json={"criterion": "FV3", "value": "4", "source_ref": "x"})
        self.assertEqual(response.status_code, 422)
        response = self.client.put(f"/api/devices/{device}/reference", json={"criterion": "FV3", "value": "NE"})
        self.assertEqual(response.status_code, 422)

    def test_dropcam_shows_functional_continuity_as_affected(self):
        from app.ejemplos import load_examples
        dropcam = load_examples()[list(PROFILES).index("dropcam-pro")]
        dims = {d["code"]: d for d in self.client.get(f"/api/devices/{dropcam}/overview").json()["dimensions"]}
        self.assertEqual(dims["CF"]["status"], "afectada")
        self.assertEqual({w["code"] for w in dims["CF"]["weak"]}, {"CF2", "CF4"})
        self.assertEqual(dims["IT"]["status"], "sin_datos")
        evaluation = self.client.get(f"/api/devices/{dropcam}/evaluation").json()
        self.assertEqual((evaluation["score_100"], evaluation["simulated"]), (37.5, True))


class OverviewTests(Base):
    def dims(self, device_id):
        return {d["code"]: d for d in self.client.get(f"/api/devices/{device_id}/overview").json()["dimensions"]}

    def test_accepted_evidence_wins_over_a_pending_proposal(self):
        from app.agent_store import save_run
        from tests.test_reference import run
        device = self.client.post("/api/devices/manual", json={"manufacturer": "Demo", "model": "X"}).json()["id"]
        save_run(device, run({"CF1": "0", "CF2": "0"}))
        self.assertEqual(self.dims(device)["CF"]["status"], "afectada")
        for code in ("CF1", "CF2"):
            self.client.post(f"/api/devices/{device}/evidence", json={"criterion": code, "value": "4", "source_ref": "prueba"})
        cf = self.dims(device)["CF"]
        self.assertEqual((cf["status"], cf["provisional"], cf["score_100"]), ("bien", False, 100))

    def test_support_status_is_included(self):
        device = self.client.post("/api/devices/manual", json={"manufacturer": "Demo", "model": "Y"}).json()["id"]
        self.client.put(f"/api/devices/{device}/support", json={"end_date": "2020-01-31", "source_ref": "fuente"})
        support = self.client.get(f"/api/devices/{device}/overview").json()["support"]
        self.assertEqual((support["status"], support["end_date"]), ("ended", "2020-01-31"))
