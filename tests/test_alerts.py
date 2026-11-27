# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Pruebas del sistema de alertas (v0.7). No se llama a la NVD ni a un servidor de correo reales."""
import os
import tempfile
from datetime import date, timedelta
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.alerts import (agent_support_date, devices_due_for_nvd, list_alerts, mark_read,
                        record_cves, send_pending_email)
from app.db import init_db, upsert_device
from app.support import review_support, save_support

SMTP_ENV = {"MRPS_SMTP_HOST": "smtp.ejemplo.test", "MRPS_ALERT_EMAIL_TO": "yo@ejemplo.test",
            "MRPS_SMTP_USER": "usuario", "MRPS_SMTP_PASSWORD": "secreto"}


class FakeSMTP:
    """Servidor de correo simulado: guarda los mensajes en lugar de enviarlos."""
    sent = []

    def __init__(self, host, port, timeout=None):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self):
        pass

    def login(self, user, password):
        self.user = user

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)


class FailingSMTP(FakeSMTP):
    def send_message(self, msg):
        raise OSError("servidor no disponible")


def cve(cve_id, published="2026-11-01T00:00:00"):
    return {"id": cve_id, "published": published, "description": f"Descripción de {cve_id}"}


class AlertTests(TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("app.db.DB_PATH", Path(directory) / "alerts.db"))
        init_db()
        self.device = upsert_device({"manufacturer": "Marca", "model": "Hub 1", "source": "manual"})
        FakeSMTP.sent = []

    def kinds(self):
        return [a["kind"] for a in list_alerts()["alerts"]]

    # --- 1. Fin de soporte -------------------------------------------------
    def test_support_alerts_are_created_once_per_state(self):
        today = date.today()
        end = today + timedelta(days=91)
        save_support(self.device, end, "https://fabricante.test/soporte")
        self.assertEqual(self.kinds(), [])                 # activo: sin alerta
        review_support(today + timedelta(days=1))           # entra en los 90 días
        review_support(today + timedelta(days=2))           # sin cambios: no se duplica
        self.assertEqual(self.kinds(), ["support_ending"])
        review_support(end + timedelta(days=1))             # pasa la fecha
        self.assertEqual(self.kinds(), ["support_ended", "support_ending"])

    def test_change_of_published_date_creates_alert(self):
        today = date.today()
        save_support(self.device, today + timedelta(days=400), "Fuente A")
        save_support(self.device, today + timedelta(days=500), "Fuente B")
        alerts = list_alerts()["alerts"]
        self.assertEqual([a["kind"] for a in alerts], ["support_changed"])
        self.assertIn("cambió", alerts[0]["title"])
        self.assertEqual(alerts[0]["source_ref"], "Fuente B")

    # --- 2. Vulnerabilidades nuevas -----------------------------------------
    def test_first_nvd_check_is_baseline_and_later_cves_alert(self):
        device = {"id": self.device, "manufacturer": "Marca", "model": "Hub 1"}
        self.assertEqual(record_cves(device, [cve("CVE-2020-0001"), cve("CVE-2021-0002")]), [])
        self.assertEqual(self.kinds(), [])                  # la línea base no avisa
        new = record_cves(device, [cve("CVE-2020-0001"), cve("CVE-2021-0002"), cve("CVE-2026-0003")])
        self.assertEqual(new, ["CVE-2026-0003"])
        record_cves(device, [cve("CVE-2026-0003")])         # repetida: no se duplica
        alerts = list_alerts()["alerts"]
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["source_ref"], "https://nvd.nist.gov/vuln/detail/CVE-2026-0003")

    def test_changing_model_resets_baseline(self):
        device = {"id": self.device, "manufacturer": "Marca", "model": "Hub 1"}
        record_cves(device, [cve("CVE-2020-0001")])
        renamed = dict(device, model="Hub 2")
        self.assertEqual(record_cves(renamed, [cve("CVE-2019-0009")]), [])
        self.assertEqual(self.kinds(), [])

    def test_devices_due_for_nvd(self):
        upsert_device({"manufacturer": "Sin modelo", "source": "manual"})
        due = devices_due_for_nvd()
        self.assertEqual([d["id"] for d in due], [self.device])
        record_cves(due[0], [])
        self.assertEqual(devices_due_for_nvd(), [])                     # ya revisado hoy
        self.assertEqual(len(devices_due_for_nvd(force=True)), 1)       # revisión manual

    # --- Lectura y correo ----------------------------------------------------
    def test_mark_read(self):
        save_support(self.device, date.today() + timedelta(days=10), "Fuente")
        self.assertEqual(list_alerts()["unread"], 1)
        mark_read()
        self.assertEqual(list_alerts()["unread"], 0)

    def test_email_digest_is_sent_once(self):
        save_support(self.device, date.today() + timedelta(days=10), "Fuente")
        with patch.dict(os.environ, {}, clear=False):
            for key in SMTP_ENV:
                os.environ.pop(key, None)
            self.assertEqual(send_pending_email(FakeSMTP), 0)      # sin configuración no se envía
        with patch.dict(os.environ, SMTP_ENV):
            self.assertEqual(send_pending_email(FakeSMTP), 1)
            self.assertEqual(send_pending_email(FakeSMTP), 0)      # ya enviada
        self.assertEqual(len(FakeSMTP.sent), 1)
        self.assertIn("Fin de soporte próximo", FakeSMTP.sent[0].get_content())
        self.assertEqual(FakeSMTP.sent[0]["To"], "yo@ejemplo.test")

    def test_failed_email_keeps_alerts_pending(self):
        save_support(self.device, date.today() + timedelta(days=10), "Fuente")
        with patch.dict(os.environ, SMTP_ENV):
            with self.assertRaises(OSError):
                send_pending_email(FailingSMTP)
            self.assertEqual(send_pending_email(FakeSMTP), 1)

    # --- Fecha extraída por el agente ----------------------------------------
    def test_agent_support_date_requires_full_date_and_verified_source(self):
        url = "https://fabricante.test/eol"
        run = {"model": "claude-x", "retrieved_urls": [url],
               "specs": {"fin_de_soporte": "2027-06-30", "fuentes": [url + "/", "https://inventada.test"]}}
        end, ref = agent_support_date(run)
        self.assertEqual(end, date(2027, 6, 30))
        self.assertIn(url, ref)
        self.assertNotIn("inventada", ref)
        for bad in ({**run, "specs": {**run["specs"], "fin_de_soporte": "2027"}},
                    {**run, "specs": {**run["specs"], "fin_de_soporte": None}},
                    {**run, "retrieved_urls": []},
                    None):
            with self.assertRaises(ValueError):
                agent_support_date(bad)

    def test_api_endpoints(self):
        from app.main import app
        with TestClient(app) as client:
            save_support(self.device, date.today() + timedelta(days=10), "Fuente")
            data = client.get("/api/alerts").json()
            self.assertEqual(data["unread"], 1)
            alert_id = data["alerts"][0]["id"]
            self.assertEqual(client.post(f"/api/alerts/{alert_id}/read").json()["unread"], 0)
            self.assertEqual(client.post("/api/alerts/999/read").status_code, 404)
            # Sin ejecución del agente no hay fecha que usar
            self.assertEqual(client.post(f"/api/devices/{self.device}/agent/support-date").status_code, 422)
            with patch.dict(os.environ, {"MRPS_SMTP_HOST": "", "MRPS_ALERT_EMAIL_TO": ""}):
                self.assertEqual(client.post("/api/alerts/test-email").status_code, 503)

    def test_periodic_nvd_watch_with_simulated_nvd(self):
        import asyncio
        import app.main as main
        answers = [[cve("CVE-2020-0001")], [cve("CVE-2020-0001"), cve("CVE-2026-0042")]]

        async def fake_search(query, max_results=2000):
            self.assertEqual(query, "Marca Hub 1")      # solo fabricante y modelo
            return answers.pop(0)

        with patch.object(main, "search_all_cves", fake_search), patch.object(main, "NVD_PAUSE_SECONDS", 0):
            self.assertEqual(asyncio.run(main.check_nvd_watch()), 0)                       # línea base
            self.assertEqual(asyncio.run(main.check_nvd_watch()), 0)                       # ya revisado hoy
            self.assertEqual(asyncio.run(main.check_nvd_watch(devices_due_for_nvd(force=True))), 1)
        self.assertEqual(self.kinds(), ["new_cve"])
