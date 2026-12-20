"""Consulta ao regulamento (Garantia 4): o texto é consultado, não carregado.

O arquivo `dados/regulamento.md` nunca entra em instruções nem no histórico. A tool
`consultar_regulamento` busca por termos e devolve só os artigos do capítulo mais
relevante, no máximo `MAX_ARTIGOS`; nenhum trecho de outro capítulo sai daqui.
Busca lexical e determinística (sem acento, sem plural), sem custo de modelo.
"""

import re
import unicodedata
from functools import lru_cache

from . import config

MAX_ARTIGOS = 3
MAX_CHARS_ARTIGO = 1500
_PESO_TITULO = 4
_STOP = {
    "a", "o", "as", "os", "um", "uma", "de", "do", "da", "dos", "das", "em", "no", "na", "nos",
    "nas", "e", "ou", "que", "qual", "quais", "quando", "como", "para", "por", "com", "ao",
    "aos", "se", "ha", "eh", "sao", "ser", "pode", "posso", "podem", "meu", "minha", "ate",
    "horas", "hora", "regra", "regras", "sobre", "ha", "tem", "existe", "funciona", "funcionam",
}


def _normalizar(texto: str) -> str:
    base = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in base if not unicodedata.combining(c)).lower()


def _termos(texto: str) -> list[str]:
    saida = []
    for t in re.findall(r"[a-z0-9]+", _normalizar(texto)):
        if t in _STOP or len(t) < 3:
            continue
        saida.append(t[:-1] if t.endswith("s") and len(t) > 4 else t)
    return saida


@lru_cache(maxsize=1)
def _capitulos() -> tuple[dict, ...]:
    """[{titulo, artigos: [{rotulo, texto}]}] lido de `dados/regulamento.md`."""
    texto = (config.DADOS / "regulamento.md").read_text(encoding="utf-8")
    capitulos: list[dict] = []
    for bloco in re.split(r"(?m)^## ", texto)[1:]:
        titulo, _, corpo = bloco.partition("\n")
        artigos = []
        for pedaco in re.split(r"(?m)^(?=\*\*Art\.)", corpo):
            pedaco = pedaco.strip()
            m = re.match(r"\*\*(Art\.[^*]*?)\*\*", pedaco)
            if m:
                artigos.append({"rotulo": m.group(1).rstrip("."), "texto": pedaco})
        capitulos.append({"titulo": titulo.strip(), "artigos": artigos})
    return tuple(capitulos)


_SINONIMOS = {
    "cachorro": ["animal", "estimacao"], "cao": ["animal", "estimacao"], "gato": ["animal", "estimacao"],
    "pet": ["animal", "estimacao"], "bicho": ["animal", "estimacao"],
    "carro": ["veiculo", "garagem"], "moto": ["veiculo", "garagem"], "estacionar": ["veiculo", "garagem"],
    "barulho": ["silencio"], "som": ["silencio"], "lixo": ["coleta", "reciclagem"],
    "reforma": ["obra"], "multa": ["penalidade", "infracao"],
}


def _expandir(termos: list[str]) -> list[str]:
    extra = [x for t in termos for x in _SINONIMOS.get(t, [])]
    return termos + extra


def _pontuar(termos: list[str], texto: str) -> int:
    """Conta ocorrências de cada termo como palavra inteira (sem acento, sem plural)."""
    palavras = [p[:-1] if p.endswith("s") and len(p) > 4 else p for p in re.findall(r"[a-z0-9]+", _normalizar(texto))]
    return sum(palavras.count(t) for t in termos)


def buscar(consulta: str) -> dict:
    """Artigos do capítulo mais relevante para a consulta (ou `nao_encontrado`)."""
    termos = _termos(consulta)
    if not termos:
        return {"status": "nao_encontrado"}
    termos = _expandir(termos)
    melhor, melhor_nota, melhor_artigos = None, 0, []
    for cap in _capitulos():
        notas = sorted(
            ((_pontuar(termos, a["texto"]), a) for a in cap["artigos"]),
            key=lambda x: -x[0],
        )
        top = [(n, a) for n, a in notas[:MAX_ARTIGOS] if n > 0]
        nota = sum(n for n, _ in top) + _PESO_TITULO * _pontuar(termos, cap["titulo"])
        if nota > melhor_nota:
            melhor, melhor_nota, melhor_artigos = cap, nota, top
    if melhor is None:
        return {"status": "nao_encontrado"}
    if not melhor_artigos:  # só o título casou: devolve os primeiros artigos do capítulo
        melhor_artigos = [(0, a) for a in melhor["artigos"][:MAX_ARTIGOS]]
    return {
        "status": "encontrado",
        "capitulo": melhor["titulo"],
        "artigos": [
            {"artigo": a["rotulo"], "texto": a["texto"][:MAX_CHARS_ARTIGO]}
            for _, a in melhor_artigos
        ],
    }
