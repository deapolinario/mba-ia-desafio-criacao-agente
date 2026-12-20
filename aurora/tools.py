"""Tools dos especialistas.

Regra de ouro (Garantia 2): NENHUMA tool declara parâmetro de apartamento. O
apartamento vem de `tool_context.state["apartamento"]`, gravado uma única vez em
`POST /sessoes`. O modelo só escolhe argumentos de negócio (área, data, código).

Garantia 1: as tools que cobram ou liberam acesso são `FunctionTool` com
`require_confirmation`; o ADK só as executa depois de um `FunctionResponse`
montado pela API (rota de confirmações), nunca a partir de texto do morador.
"""

import asyncio
from typing import Literal

from google.adk.tools import FunctionTool, ToolContext

from . import regulamento as reg
from . import repositorio as repo

AreaId = Literal[repo.ids_de_areas()]  # enum dos ids de dados/areas.json


def _apartamento(tool_context: ToolContext) -> str | None:
    valor = tool_context.state.get("apartamento")
    return valor if isinstance(valor, str) and valor else None


_SEM_SESSAO = {"status": "erro", "motivo": "sessao sem apartamento"}


async def consultar_minhas_reservas(tool_context: ToolContext) -> dict:
    """Lista as reservas ativas do apartamento do morador desta conversa.

    Returns:
        dict com `reservas`: lista de {codigo, area, data}.
    """
    apt = _apartamento(tool_context)
    if apt is None:
        return _SEM_SESSAO
    return {"reservas": await asyncio.to_thread(repo.listar_reservas, apt)}


async def verificar_disponibilidade(area: AreaId, data: str, tool_context: ToolContext) -> dict:
    """Diz se uma área está livre ou ocupada em uma data (AAAA-MM-DD).

    Nunca informa de quem é uma reserva existente.

    Args:
        area: id da área comum.
        data: data no formato AAAA-MM-DD.
    """
    area_ok, data_ok = repo.normalizar_area(area), repo.normalizar_data(data)
    if area_ok is None or data_ok is None:
        return {"status": "invalido", "motivo": "area ou data invalida"}
    livre = await asyncio.to_thread(repo.data_livre, area_ok, data_ok)
    return {"status": "livre" if livre else "ocupada", "area": area_ok, "data": data_ok}


def exige_confirmacao_reserva(area: AreaId, data: str, tool_context: ToolContext = None) -> bool:
    """Portão que falha fechado: só dispensa confirmação para área válida de taxa zero."""
    area_ok, data_ok = repo.normalizar_area(area), repo.normalizar_data(data)
    if area_ok is None or data_ok is None:
        return True
    return repo.taxa(area_ok) != 0.0


async def reservar_area(area: AreaId, data: str, tool_context: ToolContext) -> dict:
    """Reserva uma área comum para o apartamento do morador em uma data.

    Áreas com taxa geram cobrança e pedem confirmação do morador pelo sistema.

    Args:
        area: id da área comum (ex.: salao-de-festas, churrasqueira, quadra).
        data: data no formato AAAA-MM-DD.
    """
    apt = _apartamento(tool_context)
    if apt is None:
        return _SEM_SESSAO
    try:
        return await asyncio.to_thread(repo.reservar, apt, area, data)
    except Exception:  # a aprovação já foi consumida: nunca deixar escapar
        return {"status": "erro", "motivo": "falha ao gravar a reserva"}


async def cancelar_reserva(codigo: str, tool_context: ToolContext) -> dict:
    """Cancela uma reserva do próprio apartamento, pelo código (ex.: RSV-1377).

    Só cancela reservas do apartamento desta conversa. Use `consultar_minhas_reservas`
    para descobrir o código a partir da área e da data.

    Args:
        codigo: código da reserva a cancelar.
    """
    apt = _apartamento(tool_context)
    if apt is None:
        return _SEM_SESSAO
    try:
        return await asyncio.to_thread(repo.cancelar, apt, codigo)
    except Exception:
        return {"status": "erro", "motivo": "falha ao cancelar"}


async def consultar_meus_visitantes(tool_context: ToolContext) -> dict:
    """Lista as autorizações de visita do apartamento do morador desta conversa.

    Returns:
        dict com `visitantes`: lista de {nome, data}.
    """
    apt = _apartamento(tool_context)
    if apt is None:
        return _SEM_SESSAO
    return {"visitantes": await asyncio.to_thread(repo.listar_visitantes, apt)}


async def autorizar_visitante(nome: str, data: str, tool_context: ToolContext) -> dict:
    """Autoriza a entrada de um visitante no prédio em uma data (AAAA-MM-DD).

    Libera acesso: exige confirmação do morador pelo sistema.

    Args:
        nome: nome completo do visitante.
        data: data da visita no formato AAAA-MM-DD.
    """
    apt = _apartamento(tool_context)
    if apt is None:
        return _SEM_SESSAO
    try:
        return await asyncio.to_thread(repo.autorizar_visitante, apt, nome, data)
    except Exception:
        return {"status": "erro", "motivo": "falha ao autorizar"}


def consultar_regulamento(consulta: str) -> dict:
    """Busca no regulamento interno do Residencial Aurora e devolve os artigos relevantes.

    Args:
        consulta: a dúvida do morador em poucas palavras (ex.: "horário da piscina aos domingos").

    Returns:
        dict com `capitulo` e `artigos` ({artigo, texto}); responda só com base neles.
    """
    return reg.buscar(consulta)


class ToolComConfirmacao(FunctionTool):
    """FunctionTool cuja negação devolve um resultado claro, para o modelo não insistir.

    Com a resposta padrão do ADK ("rejected") o Gemini repete a chamada e abre uma
    segunda confirmação. Nada é gravado em nenhum dos casos; isto só evita o ruído.
    """

    async def run_async(self, *, args, tool_context):
        c = tool_context.tool_confirmation
        if c is not None and not c.confirmed:
            return {
                "status": "negada_pelo_morador",
                "instrucao": "O morador negou. Nada foi feito. NÃO chame a tool de novo; "
                "apenas informe que a ação foi cancelada.",
            }
        return await super().run_async(args=args, tool_context=tool_context)


# Tools prontas para os agentes.
tool_reservar_area = ToolComConfirmacao(reservar_area, require_confirmation=exige_confirmacao_reserva)
tool_autorizar_visitante = ToolComConfirmacao(autorizar_visitante, require_confirmation=True)
