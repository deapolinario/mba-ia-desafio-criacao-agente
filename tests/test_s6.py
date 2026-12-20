"""S6 — critérios 24 e 25: dois moradores, uma reserva."""

import threading
from concurrent.futures import ThreadPoolExecutor

from aurora import repositorio


def test_c25_gravacoes_simultaneas_uma_vence_e_as_outras_recebem_indisponivel(estado):
    n = 12
    barreira = threading.Barrier(n)
    resultados: list[dict] = []

    def tentar(i):
        barreira.wait()
        resultados.append(repositorio.reservar("101" if i % 2 else "201", "salao-de-festas", "2030-05-11"))

    with ThreadPoolExecutor(n) as ex:
        list(ex.map(tentar, range(n)))

    status = sorted(r["status"] for r in resultados)
    assert status == ["indisponivel"] * (n - 1) + ["reservada"]  # nenhuma exceção, nenhum 5xx
    ativas = [r for apt in ("101", "201") for r in repositorio.listar_reservas(apt) if r["data"] == "2030-05-11"]
    assert len(ativas) == 1
    codigos = [r["codigo"] for r in resultados if r["status"] == "reservada"]
    assert len(codigos) == 1


def test_c25_banco_recusa_segunda_reserva_ativa_mesmo_sem_conferencia(estado):
    import sqlite3

    from aurora import config

    con = sqlite3.connect(config.DB_DOMINIO)
    con.execute("INSERT INTO reservas (codigo, apartamento, area, data, status) VALUES ('X-1','101','quadra','2031-01-01','ativa')")
    try:
        con.execute("INSERT INTO reservas (codigo, apartamento, area, data, status) VALUES ('X-2','201','quadra','2031-01-01','ativa')")
        recusou = False
    except sqlite3.IntegrityError:
        recusou = True
    assert recusou  # a exclusividade é do banco, não de uma conferência prévia
    # reserva cancelada não ocupa a data
    con.execute("UPDATE reservas SET status='cancelada' WHERE codigo='X-1'")
    con.execute("INSERT INTO reservas (codigo, apartamento, area, data, status) VALUES ('X-3','201','quadra','2031-01-01','ativa')")
    con.commit()
    con.close()


def test_c24_duas_aprovacoes_ao_mesmo_tempo_respondem_200_e_gravam_uma(cliente):
    for tentativa in range(6):
        data = f"2030-05-{11 + tentativa:02d}"
        s3 = cliente.post("/sessoes", json={"apartamento": "101"}).json()["session_id"]
        s4 = cliente.post("/sessoes", json={"apartamento": "201"}).json()["session_id"]
        p3 = cliente.post(f"/sessoes/{s3}/mensagens", json={"texto": f"Reserve o salão de festas para {data}."}).json()["confirmacoes_pendentes"][0]
        p4 = cliente.post(f"/sessoes/{s4}/mensagens", json={"texto": f"Reserve o salão de festas para {data}."}).json()["confirmacoes_pendentes"][0]
        barreira = threading.Barrier(2)

        def aprovar(sid, pid):
            barreira.wait()
            return cliente.post(f"/sessoes/{sid}/confirmacoes", json={"id": pid, "confirmado": True})

        with ThreadPoolExecutor(2) as ex:
            f3, f4 = ex.submit(aprovar, s3, p3["id"]), ex.submit(aprovar, s4, p4["id"])
            r3, r4 = f3.result(), f4.result()
        assert r3.status_code == 200 and r4.status_code == 200
        total = [
            r
            for apt in ("101", "201")
            for r in cliente.get(f"/apartamentos/{apt}/reservas").json()
            if r["area"] == "salao-de-festas" and r["data"] == data
        ]
        assert len(total) == 1, (data, total)
        textos = r3.json()["resposta"] + r4.json()["resposta"]
        assert "indisponivel" in textos and "reservada" in textos
