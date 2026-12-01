from types import SimpleNamespace

from agent.historico import sem_recusas, ultimas_trocas


def msg(tipo, conteudo):
    return SimpleNamespace(type=tipo, content=conteudo)


CONVERSA = [
    msg("human", "p1"),
    msg("ai", "r1"),
    msg("human", "p2"),
    msg("ai", "r2"),
    msg("human", "p3"),
]


def textos(mensagens):
    return [m.content for m in mensagens]


def test_lista_vazia_devolve_vazia():
    assert ultimas_trocas([], 1) == []


def test_zero_trocas_devolve_so_a_ultima():
    assert textos(ultimas_trocas(CONVERSA, 0)) == ["p3"]


def test_uma_troca_pega_a_mais_recente():
    assert textos(ultimas_trocas(CONVERSA, 1)) == ["p2", "r2", "p3"]


def test_mais_trocas_do_que_existem_devolve_tudo():
    assert textos(ultimas_trocas(CONVERSA, 5)) == ["p1", "r1", "p2", "r2", "p3"]


def test_primeira_mensagem_sem_historico():
    assert textos(ultimas_trocas([msg("human", "oi")], 2)) == ["oi"]


def test_mensagem_ai_solta_no_inicio_e_descartada():
    mensagens = [msg("ai", "solta"), msg("human", "p1"), msg("ai", "r1"), msg("human", "p2")]
    saida = ultimas_trocas(mensagens, 3)
    assert textos(saida) == ["p1", "r1", "p2"]
    assert saida[0].type == "human"


def test_human_sem_resposta_nao_conta_como_troca():
    mensagens = [msg("human", "p1"), msg("human", "p2"), msg("ai", "r2"), msg("human", "p3")]
    assert textos(ultimas_trocas(mensagens, 2)) == ["p2", "r2", "p3"]


def eh_recusa(texto):
    return "nao encontrei" in texto


def test_sem_recusas_remove_par_com_recusa_e_mantem_a_ultima():
    mensagens = [
        msg("human", "p1"),
        msg("ai", "nao encontrei"),
        msg("human", "p2"),
        msg("ai", "r2"),
        msg("human", "p3"),
    ]
    assert textos(sem_recusas(mensagens, eh_recusa)) == ["p2", "r2", "p3"]


def test_sem_recusas_sem_recusa_nao_muda_nada():
    assert textos(sem_recusas(CONVERSA, eh_recusa)) == textos(CONVERSA)


def test_sem_recusas_nao_remove_a_ultima_mesmo_que_pareca_recusa():
    mensagens = [msg("human", "p1"), msg("ai", "r1"), msg("human", "nao encontrei")]
    assert textos(sem_recusas(mensagens, eh_recusa)) == ["p1", "r1", "nao encontrei"]


def test_sem_recusas_lista_vazia():
    assert sem_recusas([], eh_recusa) == []


def test_sem_recusas_aceita_conteudo_em_blocos():
    mensagens = [
        msg("human", "p1"),
        msg("ai", [{"type": "text", "text": "nao encontrei"}]),
        msg("human", "p2"),
    ]
    assert textos(sem_recusas(mensagens, eh_recusa)) == ["p2"]


def test_sem_recusas_remove_varios_pares():
    mensagens = [
        msg("human", "p1"),
        msg("ai", "nao encontrei"),
        msg("human", "p2"),
        msg("ai", "nao encontrei"),
        msg("human", "p3"),
        msg("ai", "r3"),
        msg("human", "p4"),
    ]
    assert textos(sem_recusas(mensagens, eh_recusa)) == ["p3", "r3", "p4"]


def test_trocas_negativo_e_tratado_como_zero():
    assert textos(ultimas_trocas(CONVERSA, -2)) == ["p3"]
