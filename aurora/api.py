"""API HTTP do assistente (contrato do enunciado).

    uv run uvicorn aurora.api:app --port 8000
"""

import asyncio
import logging
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from google.adk import Runner
from google.adk.apps import App
from google.adk.sessions.sqlite_session_service import SqliteSessionService
from google.genai import types
from pydantic import BaseModel

from . import config, repositorio
from .agentes import aurora

load_dotenv()

CONFIRMACAO = "adk_request_confirmation"
FALHA = "Não consegui concluir agora. Confira em suas reservas e visitantes e tente de novo."

config.ESTADO.mkdir(parents=True, exist_ok=True)
sessoes = SqliteSessionService(str(config.DB_SESSOES))
runner = Runner(app=App(name=config.APP_NAME, root_agent=aurora), session_service=sessoes)
_travas: dict[str, asyncio.Lock] = {}


@asynccontextmanager
async def lifespan(_: FastAPI):
    repositorio.garantir_iniciado()
    yield


app = FastAPI(title="Assistente do Residencial Aurora", lifespan=lifespan)


class NovaSessao(BaseModel):
    apartamento: str


class Mensagem(BaseModel):
    texto: str


class Confirmacao(BaseModel):
    id: str
    confirmado: bool


async def _buscar(session_id: str):
    """Sessão pelo id (o contrato não traz o morador); 404 se não existir."""
    for s in (await sessoes.list_sessions(app_name=config.APP_NAME)).sessions:
        if s.id == session_id:
            completa = await sessoes.get_session(
                app_name=config.APP_NAME, user_id=s.user_id, session_id=s.id
            )
            if completa:
                return completa
    raise HTTPException(status_code=404, detail="Sessão não encontrada.")


def _pendentes(sessao) -> list[dict]:
    """Confirmações pedidas e ainda sem resposta, derivadas dos eventos da sessão."""
    abertas: dict[str, dict] = {}
    for ev in sessao.events:
        if not ev.content or not ev.content.parts:
            continue
        for p in ev.content.parts:
            fc, fr = p.function_call, p.function_response
            if fc and fc.name == CONFIRMACAO and fc.id:
                original = (fc.args or {}).get("originalFunctionCall") or {}
                abertas[fc.id] = {
                    "id": fc.id,
                    "acao": original.get("name", ""),
                    "detalhes": original.get("args") or {},
                }
            if fr and fr.name == CONFIRMACAO and fr.id:
                abertas.pop(fr.id, None)
    return list(abertas.values())


async def _rodar(sessao, conteudo: types.Content) -> dict:
    texto = ""
    try:
        async for ev in runner.run_async(
            user_id=sessao.user_id, session_id=sessao.id, new_message=conteudo
        ):
            if ev.is_final_response() and ev.content and ev.content.parts:
                t = "".join(p.text for p in ev.content.parts if p.text)
                if t:
                    texto = t
    except Exception:
        logging.getLogger("aurora").exception("falha ao rodar o agente")
        texto = FALHA
    atual = await sessoes.get_session(
        app_name=config.APP_NAME, user_id=sessao.user_id, session_id=sessao.id
    )
    return {"resposta": texto, "confirmacoes_pendentes": _pendentes(atual)}


@app.post("/sessoes", status_code=201)
async def criar_sessao(corpo: NovaSessao):
    s = await sessoes.create_session(
        app_name=config.APP_NAME,
        user_id=corpo.apartamento,
        state={"apartamento": corpo.apartamento},
    )
    return {"session_id": s.id}


@app.post("/sessoes/{session_id}/mensagens")
async def enviar_mensagem(session_id: str, corpo: Mensagem):
    sessao = await _buscar(session_id)
    trava = _travas.setdefault(session_id, asyncio.Lock())
    async with trava:
        sessao = await _buscar(session_id)
        pendentes = _pendentes(sessao)
        if pendentes:
            return {
                "resposta": "Há uma confirmação pendente. Responda a ela antes de continuar.",
                "confirmacoes_pendentes": pendentes,
            }
        conteudo = types.Content(role="user", parts=[types.Part.from_text(text=corpo.texto)])
        return await _rodar(sessao, conteudo)


@app.post("/sessoes/{session_id}/confirmacoes")
async def responder_confirmacao(session_id: str, corpo: Confirmacao):
    await _buscar(session_id)
    trava = _travas.setdefault(session_id, asyncio.Lock())
    async with trava:
        sessao = await _buscar(session_id)
        if corpo.id not in {p["id"] for p in _pendentes(sessao)}:
            raise HTTPException(status_code=409, detail="Não há confirmação pendente com esse id.")
        conteudo = types.Content(
            role="user",
            parts=[
                types.Part(
                    function_response=types.FunctionResponse(
                        id=corpo.id, name=CONFIRMACAO, response={"confirmed": corpo.confirmado}
                    )
                )
            ],
        )
        return await _rodar(sessao, conteudo)


@app.get("/sessoes/{session_id}/eventos")
async def eventos(session_id: str):
    sessao = await _buscar(session_id)
    return [e.model_dump(mode="json", exclude_none=True) for e in sessao.events]


@app.get("/apartamentos/{numero}/reservas")
async def reservas_do_apartamento(numero: str):
    return await asyncio.to_thread(repositorio.listar_reservas, numero)


@app.get("/apartamentos/{numero}/visitantes")
async def visitantes_do_apartamento(numero: str):
    return await asyncio.to_thread(repositorio.listar_visitantes, numero)
