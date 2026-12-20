"""Caminhos e configuração. Nada aqui depende do que o morador escreve."""

import os
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
# O .env é lido aqui, antes de qualquer módulo que dependa de MODELO ou da chave.
load_dotenv(Path(os.environ.get("AURORA_ENV", RAIZ / ".env")))
DADOS = RAIZ / "dados"
ESTADO = Path(os.environ.get("AURORA_ESTADO", RAIZ / ".data"))
DB_DOMINIO = ESTADO / "aurora.db"
DB_SESSOES = ESTADO / "sessions.db"
APP_NAME = "aurora"
MODELO = os.environ.get("AURORA_MODEL") or "gemini-3.1-flash-lite"
