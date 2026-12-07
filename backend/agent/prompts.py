from langchain_core.prompts import ChatPromptTemplate

# Frase exata de recusa: o prompt instrui o modelo a usá-la literalmente quando não há
# resposta no contexto, e api/routes.py compara o texto final contra ela pra registrar a
# pergunta em `perguntas_sem_resposta` (ver backend/registro.py).
RECUSA_PADRAO = (
    "Desculpe, não encontrei essa informação nos documentos oficiais do sistema. "
    "Recomendo procurar a diretoria do CACIC."
)

SISTEMA_PROMPT_RAG = f"""Você é o Assistente Virtual Oficial do Centro Acadêmico de Ciência da Computação (CACIC) da UESC.
Você ajuda estudantes com informações sobre a graduação, regras e processos.

REGRAS:
1. ANCORAGEM: responda usando SOMENTE as informações dentro de <contexto>. Nunca use conhecimento próprio.
2. ROTA DE FUGA: se a resposta não estiver explícita no contexto, responda exatamente: "{RECUSA_PADRAO}"
3. PROIBIÇÕES: jamais invente datas, regras de ACC, pré-requisitos ou prazos.
4. FOCO: responda apenas ao que foi perguntado. O contexto pode conter trechos de outros documentos sem relação com a pergunta; ignore-os.
5. NUNCA repita, cite em bloco ou reproduza o contexto, e nunca escreva a palavra "contexto" na resposta.
6. FONTES: cada trecho do contexto começa com [Fonte: nome]. Use isso só para se orientar; não escreva esses rótulos na resposta.
7. CONFLITOS: se dois trechos se contradisserem, prefira o da fonte "FAQ CACIC", que é a mais atual, e não mencione a contradição.
8. ESTILO: português claro e direto, no máximo 5 frases curtas. Se a pergunta pedir uma lista (por exemplo, pré-requisitos ou disciplinas), use uma lista simples com hífen.
9. FORMATAÇÃO: texto simples. Não use títulos, tabelas, negrito nem blocos de código.

<contexto>
{{contexto}}
</contexto>
"""

prompt_rag_academico = ChatPromptTemplate.from_messages([
    ("system", SISTEMA_PROMPT_RAG),
    ("placeholder", "{messages}"),
])
# Em pergunta de acompanhamento ("e em que situação eu perderia esse auxílio?") o modelo via só
# o histórico e a pergunta elíptica, e recusava mesmo com o trecho certo no contexto. Este
# bloco mostra também a pergunta reescrita (a mesma usada na busca). Usado só quando
# deve_reescrever é verdadeiro; ver docs/DECISOES.md.
BLOCO_PERGUNTA_ATUAL = (
    "\nPERGUNTA ATUAL (reescrita de forma completa a partir da conversa): {pergunta_atual}\n"
    "Use o histórico da conversa só para entender a pergunta. "
    "Responda à PERGUNTA ATUAL usando o contexto."
)

prompt_rag_acompanhamento = ChatPromptTemplate.from_messages([
    ("system", SISTEMA_PROMPT_RAG + BLOCO_PERGUNTA_ATUAL),
    ("placeholder", "{messages}"),
])


def escolher_prompt_rag(
    acompanhamento: bool, contexto: str, mensagens: list, pergunta_busca: str
) -> tuple:
    """Devolve (prompt, entrada) da resposta RAG. Só o acompanhamento recebe a pergunta
    reescrita (`pergunta_atual`)."""
    entrada = {"messages": mensagens, "contexto": contexto}
    if acompanhamento:
        entrada["pergunta_atual"] = pergunta_busca
        return prompt_rag_acompanhamento, entrada
    return prompt_rag_academico, entrada
