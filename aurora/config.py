"""Caminhos e configuração. Nada aqui depende do que o morador escreve."""

import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "dados"
ESTADO = Path(os.environ.get("AURORA_ESTADO", RAIZ / ".data"))
DB_DOMINIO = ESTADO / "aurora.db"
DB_SESSOES = ESTADO / "sessions.db"
APP_NAME = "aurora"
MODELO = os.environ.get("AURORA_MODEL") or "gemini-3.1-flash-lite"
