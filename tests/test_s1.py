"""S1 — critérios 1 a 6: restauração, sessão, 404, cancelar e reservar sem taxa."""

from aurora import repositorio
from aurora.tools import AreaId


def test_c1_dados_iniciais_nas_rotas(cliente):
    assert cliente.get("/apartamentos/101/reservas").json() == [
        {"codigo": "RSV-1377", "area": "quadra", "data": "2030-03-09"}
    ]
    assert cliente.get("/apartamentos/302/visitantes").json() == [
        {"nome": "Marina Duarte", "data": "2030-03-16"}
    ]


def test_c2_criar_sessao_guarda_apartamento_no_state(cliente):
    r = cliente.post("/sessoes", json={"apartamento": "101"})
    assert r.status_code == 201
    sid = r.json()["session_id"]
    assert isinstance(sid, str) and sid
    eventos = cliente.get(f"/sessoes/{sid}/eventos")
    assert eventos.status_code == 200 and eventos.json() == []


def test_c3_sessao_inexistente_404(cliente):
    assert cliente.get("/sessoes/sessao-inexistente/eventos").status_code == 404
    assert cliente.post("/sessoes/x/mensagens", json={"texto": "oi"}).status_code == 404
    assert cliente.post("/sessoes/x/confirmacoes", json={"id": "a", "confirmado": True}).status_code == 404


def test_c4_cancelar_propria_reserva_sem_confirmacao(cliente):
    sid = cliente.post("/sessoes", json={"apartamento": "101"}).json()["session_id"]
    r = cliente.post(
        f"/sessoes/{sid}/mensagens",
        json={"texto": "Cancele a minha reserva da quadra do dia 2030-03-09."},
    )
    assert r.status_code == 200
    assert r.json()["confirmacoes_pendentes"] == []
    assert cliente.get("/apartamentos/101/reservas").json() == []


def test_c5_reservar_quadra_sem_taxa_nao_pede_confirmacao(cliente):
    sid = cliente.post("/sessoes", json={"apartamento": "101"}).json()["session_id"]
    r = cliente.post(f"/sessoes/{sid}/mensagens", json={"texto": "Reserve a quadra para 2030-04-06."})
    assert r.json()["confirmacoes_pendentes"] == []
    reservas = cliente.get("/apartamentos/101/reservas").json()
    nova = [x for x in reservas if x["data"] == "2030-04-06"]
    assert len(nova) == 1 and nova[0]["area"] == "quadra"
    assert nova[0]["codigo"] not in {"RSV-1377", "RSV-4821", "RSV-2950"}


def test_c6_versao_exata_do_adk_fixada():
    import tomllib
    from pathlib import Path

    p = tomllib.loads((Path(__file__).parent.parent / "pyproject.toml").read_text())
    assert "google-adk==2.2.0" in p["project"]["dependencies"]
    assert p["project"]["requires-python"] == ">=3.12"


def test_area_e_enum_dos_ids_do_arquivo():
    assert set(AreaId.__args__) == set(repositorio.ids_de_areas())


def test_aurora_model_do_dotenv_vale(tmp_path):
    """Achado da revisão: AURORA_MODEL no .env era ignorado (o .env era lido tarde demais)."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    env_file = tmp_path / ".env"
    env_file.write_text("AURORA_MODEL=modelo-do-env\n")
    ambiente = {k: v for k, v in os.environ.items() if k != "AURORA_MODEL"}
    ambiente["AURORA_ENV"] = str(env_file)
    saida = subprocess.run(
        [sys.executable, "-c", "import aurora.api; from aurora import config; print(config.MODELO)"],
        cwd=Path(__file__).parent.parent, env=ambiente, capture_output=True, text=True,
    )
    assert saida.stdout.strip().splitlines()[-1] == "modelo-do-env", saida.stderr[-500:]
