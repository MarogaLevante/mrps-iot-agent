# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
"""Pruebas del agente de IA con un cliente simulado (no se llama a la API real)."""
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.llm.claude_agent import SUBMIT_TOOL_NAME, run_assessment, user_prompt
from app.llm.validation import normalize_url, validate_assessment

OFFICIAL = "https://www.ejemplo-fabricante.com/soporte/politica"


def search_block(*urls):
    return NS(type="web_search_tool_result", content=[NS(type="web_search_result", url=u, title="t") for u in urls])


def submit_block(payload):
    return NS(type="tool_use", name=SUBMIT_TOOL_NAME, input=payload, id="toolu_1")


def response(blocks, stop="tool_use"):
    usage = NS(input_tokens=100, output_tokens=50, server_tool_use=NS(web_search_requests=1))
    return NS(content=blocks, stop_reason=stop, usage=usage)


class FakeClient:
    """Devuelve respuestas preparadas y guarda las peticiones recibidas."""
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []
        self.messages = self

    def create(self, **request):
        self.requests.append(request)
        return self.responses.pop(0)


PAYLOAD = {
    "dispositivo_identificado": "Ejemplo Enchufe X1",
    "especificaciones": {"control_local": "si", "fin_de_soporte": None},
    "criterios": [
        {"codigo": "IT1", "nivel": "4", "justificacion": "API local documentada", "fuente_url": OFFICIAL + "/", "cita": "local API", "confianza": 0.9},
        {"codigo": "CF2", "nivel": "3", "justificacion": "Fuente inventada", "fuente_url": "https://no-buscada.example/x"},
        {"codigo": "CS2", "nivel": "2", "justificacion": "Sin fuente"},
        {"codigo": "IT1", "nivel": "0", "justificacion": "Duplicado"},
        {"codigo": "ZZ9", "nivel": "4", "justificacion": "Código inexistente"},
    ],
}


class ValidationTests(TestCase):
    def test_sources_are_verified_against_searches(self):
        proposals, specs = validate_assessment(PAYLOAD, [OFFICIAL])
        by_code = {p["criterion"]: p for p in proposals}
        self.assertEqual(len(proposals), 20)                      # siempre un registro por criterio
        self.assertEqual(by_code["IT1"]["value"], "4")              # fuente verificada (la barra final no importa)
        self.assertTrue(by_code["IT1"]["verified"])
        self.assertEqual(by_code["CF2"]["value"], "NE")             # URL que no salió en las búsquedas
        self.assertEqual(by_code["CF2"]["proposed_value"], "3")
        self.assertEqual(by_code["CS2"]["value"], "NE")             # nivel sin fuente
        self.assertEqual(by_code["FV4"]["value"], "NE")             # criterio no evaluado
        self.assertEqual(specs["control_local"], "si")

    def test_normalize_url(self):
        self.assertEqual(normalize_url("HTTPS://Ejemplo.com/a/#x"), "https://ejemplo.com/a")
        self.assertIsNone(normalize_url("javascript:alert(1)"))


class AgentLoopTests(TestCase):
    def test_single_turn(self):
        client = FakeClient([response([search_block(OFFICIAL), submit_block(PAYLOAD)])])
        result = run_assessment({"manufacturer": "Ejemplo", "model": "X1"}, client=client, model="modelo-prueba")
        self.assertEqual(result["model"], "modelo-prueba")
        self.assertEqual(result["usage"]["web_searches"], 1)
        self.assertIn(OFFICIAL, result["retrieved_urls"])

    def test_forces_submit_when_model_stops_without_it(self):
        text_only = response([search_block(OFFICIAL), NS(type="text", text="He terminado.", citations=None)], stop="end_turn")
        client = FakeClient([text_only, response([submit_block(PAYLOAD)])])
        result = run_assessment({"manufacturer": "Ejemplo", "model": "X1"}, client=client)
        self.assertEqual(client.requests[1]["tool_choice"], {"type": "tool", "name": SUBMIT_TOOL_NAME})
        self.assertEqual({p["criterion"]: p["value"] for p in result["proposals"]}["IT1"], "4")

    def test_prompt_contains_no_network_identifiers(self):
        prompt = user_prompt({"manufacturer": "Ejemplo", "model": "X1", "ip": "192.168.1.20", "hostname": "salon-de-margarita"})
        self.assertNotIn("192.168", prompt)
        self.assertNotIn("margarita", prompt)


class AgentApiTests(TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("app.db.DB_PATH", Path(directory) / "test.db"))
        from app.db import init_db
        from app.main import app
        init_db()
        self.client = TestClient(app)
        self.device = self.client.post("/api/devices/manual", json={"manufacturer": "Ejemplo", "model": "X1"}).json()["id"]

    def test_without_api_key_returns_503(self):
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}):
            self.assertEqual(self.client.post(f"/api/devices/{self.device}/agent").status_code, 503)

    def test_proposals_need_human_acceptance(self):
        fake = FakeClient([response([search_block(OFFICIAL), submit_block(PAYLOAD)])])
        with patch("app.main.run_assessment", lambda device: run_assessment(device, client=fake)):
            run = self.client.post(f"/api/devices/{self.device}/agent").json()
        # Antes de aceptar, la evaluación no tiene ningún criterio
        evaluation = self.client.get(f"/api/devices/{self.device}/evaluation").json()
        self.assertEqual(evaluation["evidence_coverage_percent"], 0)
        # La evaluadora acepta la propuesta verificada de IT1, una a una
        it1 = next(p for p in run["proposals"] if p["criterion"] == "IT1")
        result = self.client.post(f"/api/agent/proposals/{it1['id']}/accept").json()
        self.assertEqual(result["evaluation"]["dimensions"]["IT"]["score_0_4"], 4)
        # La evidencia creada conserva la fuente y el tipo 'agente-ia'
        evidence = self.client.get(f"/api/devices/{self.device}").json()["evidence"]
        self.assertEqual((evidence[0]["source_type"], evidence[0]["source_ref"]), ("agente-ia", OFFICIAL + "/"))
        # Una propuesta ya decidida no puede volver a decidirse
        self.assertEqual(self.client.post(f"/api/agent/proposals/{it1['id']}/reject").status_code, 409)


class IncompleteSubmissionTests(TestCase):
    """La entrega cortada por longitud o sin criterios no se guarda como un estudio vacío."""

    def test_cut_submission_is_requested_again(self):
        cut = response([search_block(OFFICIAL), submit_block({"dispositivo_identificado": "Ejemplo X1"})], stop="max_tokens")
        full = response([submit_block(PAYLOAD)])
        client = FakeClient([cut, full])
        result = run_assessment({"manufacturer": "Ejemplo", "model": "X1"}, client=client, model="m")
        self.assertEqual({p["criterion"]: p["value"] for p in result["proposals"]}["IT1"], "4")
        retry = client.requests[1]
        self.assertEqual(retry["tool_choice"], {"type": "tool", "name": SUBMIT_TOOL_NAME})
        tool_result = retry["messages"][-1]["content"][0]
        self.assertEqual(tool_result["type"], "tool_result")
        self.assertTrue(tool_result["is_error"])
        self.assertEqual(tool_result["tool_use_id"], "toolu_1")

    def test_never_complete_raises_instead_of_saving_all_ne(self):
        from app.llm.claude_agent import AgentIncomplete, MAX_TURNS
        empty = [response([submit_block({"dispositivo_identificado": "Ejemplo X1"})]) for _ in range(MAX_TURNS)]
        with self.assertRaises(AgentIncomplete):
            run_assessment({"manufacturer": "Ejemplo", "model": "X1"}, client=FakeClient(empty), model="m")
