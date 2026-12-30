"""Tests for src/config.py. They need no database and never read your real .env."""

import pytest

from src import config


@pytest.fixture(autouse=True)
def fake_settings(monkeypatch):
    monkeypatch.setattr(config, "load_dotenv", lambda path: None)
    values = {
        "DB_HOST": "localhost",
        "DB_PORT": "5432",
        "DB_NAME": "testdb",
        "DB_USER": "tester",
        "DB_PASSWORD": "p@ss/word",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)


def test_special_characters_in_password_survive():
    assert config.get_database_url().password == "p@ss/word"


def test_password_is_hidden_when_printed():
    assert "p@ss" not in str(config.get_database_url())


def test_missing_setting_is_named(monkeypatch):
    monkeypatch.delenv("DB_PASSWORD")
    with pytest.raises(config.ConfigError, match="DB_PASSWORD"):
        config.get_database_url()


def test_port_must_be_a_number(monkeypatch):
    monkeypatch.setenv("DB_PORT", "abc")
    with pytest.raises(config.ConfigError, match="DB_PORT"):
        config.get_database_url()
