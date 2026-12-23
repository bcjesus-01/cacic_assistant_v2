"""Recorte do histórico enviado ao prompt de resposta (lógica pura, sem LangChain).

Trabalha com qualquer objeto que tenha o atributo `.type` ("human" ou "ai"), como as
mensagens do LangChain.
"""

from agent.reescrita import extrair_texto


def ultimas_trocas(mensagens: list, trocas: int) -> list:
    """Devolve as `trocas` últimas trocas completas (human + ai) antes da pergunta atual,
    mais a própria pergunta atual (a última mensagem).

    Serve para reduzir a interferência de respostas antigas no prompt de resposta: a
    pergunta reescrita já carrega o assunto, então o histórico longo só atrapalha.
    Mensagens soltas ou fora de ordem são descartadas; a saída sempre começa numa
    mensagem "human". `trocas=0` (ou negativo, tratado como 0) devolve só a última mensagem;
    lista vazia devolve vazia.
    """
    if not mensagens:
        return []
    anteriores = mensagens[:-1]
    pares = [
        (atual, proxima)
        for atual, proxima in zip(anteriores, anteriores[1:], strict=False)
        if atual.type == "human" and proxima.type == "ai"
    ]
    escolhidas = pares[-trocas:] if trocas > 0 else []
    return [m for par in escolhidas for m in par] + [mensagens[-1]]


def sem_recusas(mensagens: list, eh_recusa) -> list:
    """Remove do histórico os pares (human, ai) cuja resposta ai é uma recusa.

    `eh_recusa` é um predicado sobre o texto da resposta (assim este módulo não importa
    os prompts). A última mensagem (pergunta atual) é sempre mantida.
    """
    saida: list = []
    anteriores = mensagens[:-1]
    i = 0
    while i < len(anteriores):
        atual = anteriores[i]
        proxima = anteriores[i + 1] if i + 1 < len(anteriores) else None
        if (
            atual.type == "human"
            and proxima is not None
            and proxima.type == "ai"
            and eh_recusa(extrair_texto(proxima.content))
        ):
            i += 2
            continue
        saida.append(atual)
        i += 1
    return saida + mensagens[-1:]
