from agent.prompts import (
    BLOCO_PERGUNTA_ATUAL,
    SISTEMA_PROMPT_RAG,
    escolher_prompt_rag,
    prompt_rag_academico,
    prompt_rag_acompanhamento,
)


def _system(prompt, **entrada):
    return prompt.format_messages(messages=[], **entrada)[0].content


def test_acompanhamento_aceita_chaves_na_pergunta():
    texto = _system(
        prompt_rag_acompanhamento, contexto="trecho", pergunta_atual="Qual {chave}?"
    )
    assert "PERGUNTA ATUAL" in texto
    assert "Qual {chave}?" in texto


def test_prompt_comum_nao_tem_pergunta_atual():
    texto = _system(prompt_rag_academico, contexto="trecho")
    assert "PERGUNTA ATUAL" not in texto


def test_acompanhamento_comeca_com_o_prompt_base():
    base = _system(prompt_rag_academico, contexto="trecho")
    texto = _system(prompt_rag_acompanhamento, contexto="trecho", pergunta_atual="x")
    assert texto.startswith(base)
    assert "{pergunta_atual}" in BLOCO_PERGUNTA_ATUAL
    assert "{contexto}" in SISTEMA_PROMPT_RAG


def test_escolher_prompt_sem_acompanhamento():
    prompt, entrada = escolher_prompt_rag(False, "ctx", [], "pergunta")
    assert "pergunta_atual" not in entrada
    assert "PERGUNTA ATUAL" not in prompt.format_messages(**entrada)[0].content


def test_escolher_prompt_com_acompanhamento():
    prompt, entrada = escolher_prompt_rag(True, "ctx", [], "pergunta reescrita")
    assert entrada["pergunta_atual"] == "pergunta reescrita"
    assert "pergunta reescrita" in prompt.format_messages(**entrada)[0].content


def test_bloco_vem_depois_do_contexto():
    texto = _system(prompt_rag_acompanhamento, contexto="trecho", pergunta_atual="x")
    assert texto.index("PERGUNTA ATUAL") > texto.index("</contexto>")
