# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
from datetime import date
from unittest import TestCase

from app.framework import CRITERIA
from app.scoring import evaluate
from app.support_sources import hue_date, nest_date, official_source


class FrameworkTests(TestCase):
    def test_all_criteria_have_five_levels(self):
        self.assertEqual(len(CRITERIA), 20)
        self.assertTrue(all(len(item["levels"]) == 5 for item in CRITERIA.values()))

    def test_unknown_and_invalid_evidence_do_not_count(self):
        result = evaluate([
            {"criterion": "CF1", "value": "4"}, {"criterion": "CF1", "value": "NE"},
            {"criterion": "CF2", "value": "0"}, {"criterion": "CF3", "value": "1.5"},
            {"criterion": "OTRO", "value": "4"},
        ])
        self.assertEqual((result["score_100"], result["evidence_coverage_percent"]), (0, 5))
        self.assertTrue(result["provisional"])

    def test_official_source_parsers_and_exact_match(self):
        self.assertEqual(hue_date("Philips Hue bridge V1 30 April 2020"), date(2020, 4, 30))
        nest = "End of support for Nest Learning Thermostats starting on October 25, 2025."
        self.assertEqual(nest_date(nest), date(2025, 10, 25))
        with self.assertRaises(ValueError):
            hue_date("Philips Hue bridge V1 30 April 2020 Philips Hue bridge V1 1 May 2020")
        self.assertIsNone(official_source({"manufacturer": "Philips Hue", "model": "Bridge v2"}))

    def test_word_example_and_scenarios(self):
        values = {
            "CF": [4, 3, 2, 3], "IT": [3, 3, 2, "NE"], "CS": [3, 2, 2, 3],
            "RM": [1, 2, 1, 2], "FV": [2, 1, 0, 1],
        }
        result = evaluate([
            {"criterion": f"{group}{i}", "value": value}
            for group, levels in values.items() for i, value in enumerate(levels, 1)
        ])
        self.assertEqual(result["score_100"], 53.3)
        self.assertEqual(result["evidence_coverage_percent"], 95)
        self.assertFalse(result["provisional"])
        self.assertEqual(set(result["scenarios"]), set("ABCDE"))
        self.assertEqual(result["scenarios"]["B"]["score_100"], 68.8)
        self.assertEqual(result["scenarios"]["B"]["evaluated"], 4)
        self.assertEqual(result["scenarios"]["B"]["total"], 5)
        self.assertEqual(CRITERIA["CF2"]["name"], "Funcionamiento sin servicios cloud del fabricante")
