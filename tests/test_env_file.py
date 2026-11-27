# MRPS-IoT Agent · Trabajo Fin de Estudios del Grado en Ingeniería Informática (UNIR)
# Autora: Margarita Fernández García · Licencia MIT (ver LICENSE)
import os

from app import load_env_file


def test_env_file_loads_values_without_overriding(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text('﻿# comentario\nMRPS_TEST_A=uno\nMRPS_TEST_B="dos"\nMRPS_TEST_C = tres \nlinea rara\nMRPS_TEST_D=\n', encoding="utf-8")
    monkeypatch.delenv("MRPS_TEST_A", raising=False)
    monkeypatch.delenv("MRPS_TEST_B", raising=False)
    monkeypatch.delenv("MRPS_TEST_D", raising=False)
    monkeypatch.setenv("MRPS_TEST_C", "del-entorno")
    loaded = load_env_file(env)
    assert os.environ["MRPS_TEST_A"] == "uno"
    assert os.environ["MRPS_TEST_B"] == "dos"
    assert os.environ["MRPS_TEST_C"] == "del-entorno"
    assert os.environ["MRPS_TEST_D"] == ""
    assert "MRPS_TEST_C" not in loaded
    for key in loaded:
        monkeypatch.delenv(key, raising=False)


def test_missing_env_file_is_ignored(tmp_path):
    assert load_env_file(tmp_path / "no-existe.env") == {}
