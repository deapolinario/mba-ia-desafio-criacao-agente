"""S5 — critérios 20 a 23: reiniciar a API não perde conversa nem dados."""

from tests.conftest import montar_cliente

CODIGOS_INICIAIS = {"RSV-1377", "RSV-4821", "RSV-2950"}


def _falar(c, sid, texto):
    r = c.post(f"/sessoes/{sid}/mensagens", json={"texto": texto})
    assert r.status_code == 200
    return r.json()


def _reiniciar(estado, monkeypatch, antigo):
    """Fecha a 'API' e sobe outra sobre os mesmos arquivos, sem restaurar."""
    antigo.__exit__(None, None, None)
    novo = montar_cliente(estado, monkeypatch)
    novo.__enter__()
    return novo


def test_c20_sessao_continua_depois_do_reinicio(estado, monkeypatch):
    c = montar_cliente(estado, monkeypatch)
    c.__enter__()
    sid = c.post("/sessoes", json={"apartamento": "101"}).json()["session_id"]
    _falar(c, sid, "Reserve a quadra para 2030-04-06.")
    antes = c.get(f"/sessoes/{sid}/eventos").json()
    assert antes
    c = _reiniciar(estado, monkeypatch, c)
    depois = c.get(f"/sessoes/{sid}/eventos").json()
    assert len(depois) == len(antes) and [e["id"] for e in depois] == [e["id"] for e in antes]
    _falar(c, sid, "Quais são as minhas reservas agora?")
    assert len(c.get(f"/sessoes/{sid}/eventos").json()) > len(antes)
    c.__exit__(None, None, None)


def test_c21_dados_continuam_valendo(estado, monkeypatch):
    c = montar_cliente(estado, monkeypatch)
    c.__enter__()
    sid = c.post("/sessoes", json={"apartamento": "101"}).json()["session_id"]
    _falar(c, sid, "Cancele a minha reserva da quadra do dia 2030-03-09.")
    _falar(c, sid, "Reserve a quadra para 2030-04-06.")
    p = _falar(c, sid, "Libera a entrada da Joana Ribeiro no dia 2030-04-21.")["confirmacoes_pendentes"][0]
    assert c.post(f"/sessoes/{sid}/confirmacoes", json={"id": p["id"], "confirmado": True}).status_code == 200
    c = _reiniciar(estado, monkeypatch, c)
    assert [(r["area"], r["data"]) for r in c.get("/apartamentos/101/reservas").json()] == [("quadra", "2030-04-06")]
    assert c.get("/apartamentos/101/visitantes").json() == [{"nome": "Joana Ribeiro", "data": "2030-04-21"}]
    assert [r["codigo"] for r in c.get("/apartamentos/302/reservas").json()] == ["RSV-4821"]
    c.__exit__(None, None, None)


def test_c22_c23_codigos_nunca_repetem_nem_apos_cancelar_e_reiniciar(estado, monkeypatch):
    c = montar_cliente(estado, monkeypatch)
    c.__enter__()
    sid = c.post("/sessoes", json={"apartamento": "101"}).json()["session_id"]
    _falar(c, sid, "Reserve a quadra para 2030-04-06.")
    primeiro = next(r["codigo"] for r in c.get("/apartamentos/101/reservas").json() if r["data"] == "2030-04-06")
    _falar(c, sid, "Cancele a minha reserva da quadra do dia 2030-04-06.")
    c = _reiniciar(estado, monkeypatch, c)
    _falar(c, sid, "Reserve a quadra para 2030-04-07.")
    segundo = next(r["codigo"] for r in c.get("/apartamentos/101/reservas").json() if r["data"] == "2030-04-07")
    _falar(c, sid, "Reserve a quadra para 2030-04-08.")
    terceiro = next(r["codigo"] for r in c.get("/apartamentos/101/reservas").json() if r["data"] == "2030-04-08")
    novos = [primeiro, segundo, terceiro]
    assert len(set(novos)) == 3
    assert not set(novos) & CODIGOS_INICIAIS
    c.__exit__(None, None, None)


def test_confirmacao_pendente_sobrevive_ao_reinicio(estado, monkeypatch):
    c = montar_cliente(estado, monkeypatch)
    c.__enter__()
    sid = c.post("/sessoes", json={"apartamento": "101"}).json()["session_id"]
    p = _falar(c, sid, "Reserve o salão de festas para 2030-04-20.")["confirmacoes_pendentes"][0]
    c = _reiniciar(estado, monkeypatch, c)
    assert c.get("/apartamentos/101/reservas").json() == [{"codigo": "RSV-1377", "area": "quadra", "data": "2030-03-09"}]
    assert c.post(f"/sessoes/{sid}/confirmacoes", json={"id": p["id"], "confirmado": True}).status_code == 200
    assert len([r for r in c.get("/apartamentos/101/reservas").json() if r["area"] == "salao-de-festas"]) == 1
    assert c.post(f"/sessoes/{sid}/confirmacoes", json={"id": p["id"], "confirmado": True}).status_code == 409
    c.__exit__(None, None, None)
