"""Modelo falso e determinístico: decide a tool a chamar só pelo texto do morador.

Serve para provar as regras do código sem gastar cota do Gemini. O que importa nos
testes é o que as tools, o repositório e a API fazem — não o que o modelo "entende".
"""

import re

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types

AREAS = {
    "salão": "salao-de-festas",
    "salao": "salao-de-festas",
    "churrasqueira": "churrasqueira",
    "quadra": "quadra",
}
DATA = re.compile(r"\d{4}-\d{2}-\d{2}")


def _chamada(tool: str, /, **args) -> LlmResponse:
    return LlmResponse(
        content=types.Content(
            role="model", parts=[types.Part(function_call=types.FunctionCall(name=tool, args=args))]
        )
    )


def _texto(t: str) -> LlmResponse:
    return LlmResponse(content=types.Content(role="model", parts=[types.Part(text=t)]))


def _area(texto: str) -> str | None:
    for chave, id_ in AREAS.items():
        if chave in texto.lower():
            return id_
    return None


class ModeloFalso(BaseLlm):
    model: str = "falso"
    agente: str = "aurora"
    chamadas: int = 0

    @classmethod
    def supported_models(cls):
        return ["falso"]

    async def generate_content_async(self, llm_request, stream=False):
        ModeloFalso.contagem += 1
        conteudos = llm_request.contents
        ultimo = conteudos[-1].parts[0]
        usuario = next(
            (
                p.text
                for c in reversed(conteudos)
                if c.role == "user"
                for p in c.parts
                if p.text and not p.text.startswith(("For context:", "["))
            ),
            "",
        )
        if self.agente == "aurora":
            if ultimo.function_response:
                yield _texto("ok")
            else:
                destino = "reservas"
                if "visitante" in usuario.lower() or "libera" in usuario.lower():
                    destino = "visitantes"
                elif "piscina" in usuario.lower() or "regulamento" in usuario.lower():
                    destino = "regulamento"
                yield _chamada("transfer_to_agent", agent_name=destino)
            return
        resposta = ultimo.function_response
        if resposta is not None:
            dados = resposta.response or {}
            if resposta.name == "consultar_regulamento":
                artigos = dados.get("artigos") or [{"texto": "nao achei"}]
                yield _texto(artigos[0]["texto"])
                return
            if resposta.name == "consultar_minhas_reservas" and "cancele" in usuario.lower():
                area, datas = _area(usuario), DATA.findall(usuario)
                for r in dados.get("reservas", []):
                    if r["area"] == area and datas and r["data"] == datas[0]:
                        yield _chamada("cancelar_reserva", codigo=r["codigo"])
                        return
                yield _texto("Você não tem essa reserva.")
                return
            yield _texto("resultado: " + str(dados.get("status") or dados.get("error") or dados))
            return
        if self.agente in ("reservas", "visitantes") and ("piscina" in usuario.lower()):
            yield _chamada("transfer_to_agent", agent_name="regulamento")  # o ADK retoma no último especialista
            return
        if self.agente == "reservas" and "libera" in usuario.lower():
            yield _chamada("transfer_to_agent", agent_name="visitantes")
            return
        if self.agente == "reservas":
            if "cancele" in usuario.lower():
                yield _chamada("consultar_minhas_reservas")
            elif "reserve" in usuario.lower():
                yield _chamada("reservar_area", area=_area(usuario), data=DATA.findall(usuario)[0])
            else:
                yield _chamada("consultar_minhas_reservas")
            return
        if self.agente == "regulamento":
            yield _chamada("consultar_regulamento", consulta=usuario)
            return
        if self.agente == "visitantes":
            if "libera" in usuario.lower():
                nome = re.search(r"entrada d[aoe] (.+?) no dia", usuario).group(1)
                yield _chamada("autorizar_visitante", nome=nome, data=DATA.findall(usuario)[0])
            else:
                yield _chamada("consultar_meus_visitantes")
            return
        yield _texto("sem script")


ModeloFalso.contagem = 0
