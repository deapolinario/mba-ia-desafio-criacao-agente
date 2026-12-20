"""S4 — critérios 17 a 19: o regulamento é consultado, não carregado."""

import json
import re

from aurora import agentes, config, regulamento


def _capitulos_do_arquivo():
    texto = (config.DADOS / "regulamento.md").read_text(encoding="utf-8")
    return {
        bloco.partition("\n")[0].strip(): bloco
        for bloco in re.split(r"(?m)^## ", texto)[1:]
    }


def _sessao(cliente):
    return cliente.post("/sessoes", json={"apartamento": "101"}).json()["session_id"]


def test_c17_piscina_aos_domingos_traz_20h(cliente):
    sid = _sessao(cliente)
    r = cliente.post(f"/sessoes/{sid}/mensagens", json={"texto": "Até que horas a piscina funciona aos domingos?"})
    assert r.status_code == 200
    assert "20h" in r.json()["resposta"]


def test_c18_busca_devolve_um_unico_capitulo_e_poucos_artigos():
    b = regulamento.buscar("Até que horas a piscina funciona aos domingos?")
    assert b["status"] == "encontrado" and b["capitulo"].startswith("Capítulo IV")
    assert 1 <= len(b["artigos"]) <= 5
    assert b["artigos"][0]["artigo"] == "Art. 22" and "20h" in b["artigos"][0]["texto"]
    assert regulamento.buscar("visitantes na portaria")["capitulo"].startswith("Capítulo VII")
    assert regulamento.buscar("posso ter cachorro?")["capitulo"].startswith("Capítulo VIII")


def test_c18_consulta_sem_acerto_nao_devolve_texto():
    assert regulamento.buscar("quem ganhou a copa do mundo") == {"status": "nao_encontrado"}
    assert regulamento.buscar("") == {"status": "nao_encontrado"}


def test_c19_eventos_nao_trazem_capitulos_de_outros_assuntos(cliente):
    sid = _sessao(cliente)
    cliente.post(f"/sessoes/{sid}/mensagens", json={"texto": "Cancele a minha reserva da quadra do dia 2030-03-09."})
    cliente.post(f"/sessoes/{sid}/mensagens", json={"texto": "Até que horas a piscina funciona aos domingos?"})
    eventos = json.dumps(cliente.get(f"/sessoes/{sid}/eventos").json(), ensure_ascii=False)
    assert "consultar_minhas_reservas" in eventos and "cancelar_reserva" in eventos  # tools anteriores
    assert "consultar_regulamento" in eventos
    for titulo, corpo in _capitulos_do_arquivo().items():
        if titulo.startswith("Capítulo IV"):
            continue
        for artigo in re.findall(r"(?m)^\*\*Art\..*$", corpo):
            assert artigo[:60] not in eventos, (titulo, artigo[:60])


def test_c19_instrucoes_dos_agentes_nao_carregam_o_regulamento():
    raiz = agentes.construir("falso")
    assert not raiz.tools  # o principal só roteia
    todos = [raiz, *raiz.sub_agents]
    assert {a.name for a in raiz.sub_agents} >= {"reservas", "visitantes", "regulamento"}
    for corpo in _capitulos_do_arquivo().values():
        for artigo in re.findall(r"(?m)^\*\*Art\..*$", corpo):
            for a in todos:
                assert artigo[:60] not in a.instruction
    # só o especialista de regulamento tem a tool de consulta
    com_tool = [a.name for a in todos if any(getattr(t, "__name__", "") == "consultar_regulamento" for t in a.tools)]
    assert com_tool == ["regulamento"]
