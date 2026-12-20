import pytest
from fastapi.testclient import TestClient
from google.adk import Runner
from google.adk.apps import App
from google.adk.sessions.sqlite_session_service import SqliteSessionService

from aurora import agentes, api, config, repositorio
from tests.fakes import ModeloFalso


@pytest.fixture
def estado(tmp_path, monkeypatch):
    """Banco e sessões isolados em um diretório temporário."""
    monkeypatch.setattr(config, "ESTADO", tmp_path)
    monkeypatch.setattr(config, "DB_DOMINIO", tmp_path / "aurora.db")
    monkeypatch.setattr(config, "DB_SESSOES", tmp_path / "sessions.db")
    repositorio.iniciar(semear=True)
    return tmp_path


def _raiz_falsa():
    """Mesma topologia, modelo falso por agente."""
    raiz = agentes.construir(ModeloFalso(agente="aurora"))
    for sub in raiz.sub_agents:
        sub.model = ModeloFalso(agente=sub.name)
    return raiz


def montar_cliente(estado, monkeypatch):
    sessoes = SqliteSessionService(str(config.DB_SESSOES))
    runner = Runner(app=App(name=config.APP_NAME, root_agent=_raiz_falsa()), session_service=sessoes)
    monkeypatch.setattr(api, "sessoes", sessoes)
    monkeypatch.setattr(api, "runner", runner)
    return TestClient(api.app)


@pytest.fixture
def cliente(estado, monkeypatch):
    with montar_cliente(estado, monkeypatch) as c:
        yield c
