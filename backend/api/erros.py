"""Classificação de erros do Gemini (módulo puro, sem importar classes do google/langchain)."""

import re

_PADRAO_429 = re.compile(r"(?<!\d)429(?!\d)")
_MARCAS_COTA = ("resource_exhausted", "quota", "rate limit", "rate_limit")


def _codigo(exc: BaseException) -> int | None:
    for atributo in ("status_code", "code", "http_status"):
        valor = getattr(exc, atributo, None)
        if isinstance(valor, int):
            return valor
    resposta = getattr(exc, "response", None)
    valor = getattr(resposta, "status_code", None)
    return valor if isinstance(valor, int) else None


def eh_erro_de_cota(exc: BaseException | None) -> bool:
    """True se a exceção (ou alguma da cadeia __cause__/__context__) indica cota esgotada:
    código 429, ou mensagem/tipo com RESOURCE_EXHAUSTED ou "quota"."""
    visto: set[int] = set()
    while exc is not None and id(exc) not in visto:
        visto.add(id(exc))
        if _codigo(exc) == 429:
            return True
        texto = f"{type(exc).__name__} {exc}".lower()
        if any(m in texto for m in _MARCAS_COTA) or _PADRAO_429.search(texto):
            return True
        exc = exc.__cause__ or exc.__context__
    return False


def peso_da_mensagem(mensagens_existentes: int) -> int:
    """Chamadas ao Gemini que a mensagem custa: acompanhamento reescreve a pergunta (2)."""
    return 2 if mensagens_existentes else 1
