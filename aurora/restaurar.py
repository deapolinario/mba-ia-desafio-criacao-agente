"""Restaura reservas e visitantes ao estado de `dados/` e apaga as sessões.

    uv run python -m aurora.restaurar

Só LÊ `dados/`; escreve apenas em `.data/`.
"""

from . import config, repositorio


def main() -> None:
    repositorio.apagar_banco()
    for sufixo in ("", "-wal", "-shm"):
        config.DB_SESSOES.with_name(config.DB_SESSOES.name + sufixo).unlink(missing_ok=True)
    repositorio.iniciar(semear=True)
    print("Dados restaurados a partir de dados/ (sessões apagadas).")


if __name__ == "__main__":
    main()
