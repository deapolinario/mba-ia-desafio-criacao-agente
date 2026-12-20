"""Dados do condomínio em SQLite. É aqui que as regras que mudam resultado moram.

- Exclusividade: índice único parcial `ux_reserva_ativa` (área, data) para reservas
  ativas; o conflito é decidido pelo banco no instante da gravação.
- Código de reserva: contador persistido + UNIQUE(codigo); reserva cancelada nunca
  é apagada, então seu código não volta.
- Todas as funções recebem o apartamento da SESSÃO; nada daqui lê texto do morador.
"""

import json
import re
import sqlite3
from datetime import date

from . import config

_SCHEMA = """
CREATE TABLE IF NOT EXISTS reservas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL UNIQUE,
    apartamento TEXT NOT NULL,
    area TEXT NOT NULL,
    data TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ativa', 'cancelada'))
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_reserva_ativa
    ON reservas (area, data) WHERE status = 'ativa';
CREATE TABLE IF NOT EXISTS visitantes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    apartamento TEXT NOT NULL,
    nome TEXT NOT NULL,
    data TEXT NOT NULL,
    UNIQUE (apartamento, nome, data)
);
CREATE TABLE IF NOT EXISTS contador (
    nome TEXT PRIMARY KEY,
    valor INTEGER NOT NULL
);
"""

_DATA_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _conectar() -> sqlite3.Connection:
    config.ESTADO.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(config.DB_DOMINIO, timeout=15, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=15000")
    return con


def _ler_json(nome: str):
    return json.loads((config.DADOS / nome).read_text(encoding="utf-8"))


def areas() -> dict[str, dict]:
    """Áreas de `dados/areas.json`, indexadas por id."""
    return {a["id"]: a for a in _ler_json("areas.json")}


def ids_de_areas() -> tuple[str, ...]:
    return tuple(areas())


def normalizar_area(area) -> str | None:
    """Devolve o id da área só se for exatamente um id conhecido."""
    return area if isinstance(area, str) and area in areas() else None


def normalizar_data(data) -> str | None:
    """Devolve a data só se for AAAA-MM-DD e existir no calendário."""
    if not isinstance(data, str) or not _DATA_ISO.match(data):
        return None
    try:
        date.fromisoformat(data)
    except ValueError:
        return None
    return data


def taxa(area: str) -> float | None:
    a = areas().get(area)
    return None if a is None else float(a["taxa"])


def iniciar(*, semear: bool = False) -> None:
    """Cria o esquema; com `semear`, carrega o estado inicial de `dados/`."""
    con = _conectar()
    try:
        con.executescript(_SCHEMA)
        if semear:
            con.execute("BEGIN IMMEDIATE")
            for r in _ler_json("reservas.json"):
                con.execute(
                    "INSERT INTO reservas (codigo, apartamento, area, data, status)"
                    " VALUES (?,?,?,?, 'ativa')",
                    (r["codigo"], r["apartamento"], r["area"], r["data"]),
                )
            for v in _ler_json("visitantes.json"):
                con.execute(
                    "INSERT INTO visitantes (apartamento, nome, data) VALUES (?,?,?)",
                    (v["apartamento"], v["nome"], v["data"]),
                )
            maior = max(
                int(re.sub(r"\D", "", r["codigo"]) or 0) for r in _ler_json("reservas.json")
            )
            con.execute("INSERT INTO contador (nome, valor) VALUES ('reserva', ?)", (maior,))
            con.execute("COMMIT")
    finally:
        con.close()


def garantir_iniciado() -> None:
    """Sobe a API sem restauração prévia: cria e semeia só se o banco não existe."""
    existia = config.DB_DOMINIO.exists()
    iniciar(semear=not existia)


def apagar_banco() -> None:
    for sufixo in ("", "-wal", "-shm"):
        caminho = config.DB_DOMINIO.with_name(config.DB_DOMINIO.name + sufixo)
        caminho.unlink(missing_ok=True)


def listar_reservas(apartamento: str) -> list[dict]:
    con = _conectar()
    try:
        linhas = con.execute(
            "SELECT codigo, area, data FROM reservas"
            " WHERE apartamento = ? AND status = 'ativa' ORDER BY data, codigo",
            (apartamento,),
        ).fetchall()
        return [dict(l) for l in linhas]
    finally:
        con.close()


def listar_visitantes(apartamento: str) -> list[dict]:
    con = _conectar()
    try:
        linhas = con.execute(
            "SELECT nome, data FROM visitantes WHERE apartamento = ? ORDER BY data, nome",
            (apartamento,),
        ).fetchall()
        return [dict(l) for l in linhas]
    finally:
        con.close()


def data_livre(area: str, data: str) -> bool:
    """Só diz livre/ocupada: nunca de quem é a reserva."""
    con = _conectar()
    try:
        return (
            con.execute(
                "SELECT 1 FROM reservas WHERE area = ? AND data = ? AND status = 'ativa'",
                (area, data),
            ).fetchone()
            is None
        )
    finally:
        con.close()


def reservar(apartamento: str, area, data) -> dict:
    """Grava a reserva. O índice único decide a disputa, não uma conferência prévia."""
    area_ok, data_ok = normalizar_area(area), normalizar_data(data)
    if area_ok is None or data_ok is None:
        return {"status": "invalido", "motivo": "area ou data invalida"}
    con = _conectar()
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            con.execute("UPDATE contador SET valor = valor + 1 WHERE nome = 'reserva'")
            n = con.execute("SELECT valor FROM contador WHERE nome = 'reserva'").fetchone()[0]
            codigo = f"RSV-{n}"
            con.execute(
                "INSERT INTO reservas (codigo, apartamento, area, data, status)"
                " VALUES (?,?,?,?, 'ativa')",
                (codigo, apartamento, area_ok, data_ok),
            )
            con.execute("COMMIT")
        except sqlite3.IntegrityError:
            con.execute("ROLLBACK")
            return {"status": "indisponivel", "area": area_ok, "data": data_ok}
        return {"status": "reservada", "codigo": codigo, "area": area_ok, "data": data_ok}
    finally:
        con.close()


def cancelar(apartamento: str, codigo) -> dict:
    """Cancela só reserva ativa do próprio apartamento; nunca apaga a linha."""
    con = _conectar()
    try:
        cur = con.execute(
            "UPDATE reservas SET status = 'cancelada'"
            " WHERE codigo = ? AND apartamento = ? AND status = 'ativa'",
            (codigo, apartamento),
        )
        if cur.rowcount == 0:
            return {"status": "nao_encontrada"}
        return {"status": "cancelada", "codigo": codigo}
    finally:
        con.close()


def autorizar_visitante(apartamento: str, nome, data) -> dict:
    data_ok = normalizar_data(data)
    nome = nome.strip() if isinstance(nome, str) else ""
    if not nome or data_ok is None:
        return {"status": "invalido", "motivo": "nome ou data invalida"}
    con = _conectar()
    try:
        cur = con.execute(
            "INSERT OR IGNORE INTO visitantes (apartamento, nome, data) VALUES (?,?,?)",
            (apartamento, nome, data_ok),
        )
        estado = "autorizado" if cur.rowcount else "ja_autorizado"
        return {"status": estado, "nome": nome, "data": data_ok}
    finally:
        con.close()
