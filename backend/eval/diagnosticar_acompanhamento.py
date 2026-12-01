#!/usr/bin/env python3
"""Compara variantes do prompt de resposta em perguntas de acompanhamento, com o MESMO contexto.

Hipótese: o prompt de resposta recebe só o histórico + a pergunta elíptica, não a pergunta
reescrita, e por isso recusa mesmo com o trecho certo em 1º. Para cada item, reescreve e
recupera uma vez; depois chama cada variante N vezes sobre o mesmo contexto.

Variantes: atual (prompt de produção), reescrita (pergunta reescrita no system),
reescrita_curto (igual, mas só a última troca no histórico, sem pares de recusa).
Os ids padrão são só do conjunto de desenvolvimento: o held-out não pode motivar ajuste de prompt.

Uso (dentro do contêiner do backend, em backend/, com QDRANT_URL e GOOGLE_API_KEY no ambiente;
CHAMA O GEMINI de verdade):
    uv run python eval/diagnosticar_acompanhamento.py
    uv run python eval/diagnosticar_acompanhamento.py --ids fu-mf-desligamento --n 3 --pausa 6
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "eval"))

from avaliar import MARCA_RECUSA, julgar, normalizar  # noqa: E402
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, trim_messages  # noqa: E402
from langchain_core.prompts import ChatPromptTemplate  # noqa: E402
from langchain_huggingface import HuggingFaceEmbeddings  # noqa: E402
from langchain_qdrant import QdrantVectorStore  # noqa: E402

from agent.contexto import montar_contexto, nome_fonte, selecionar  # noqa: E402
from agent.historico import sem_recusas, ultimas_trocas  # noqa: E402
from agent.llm import instanciar_gemini  # noqa: E402
from agent.prompts import SISTEMA_PROMPT_RAG, prompt_rag_academico  # noqa: E402
from agent.reescrita import (  # noqa: E402
    INSTRUCAO_REESCRITA,
    deve_reescrever,
    extrair_texto,
    limpar_reescrita,
    montar_historico_textual,
)

IDS_PADRAO = [
    "fu-mf-desligamento",
    "fu-segunda-chamada-sistema",
    "fu-estagio-disciplina",
]
VARIANTES = ["atual", "reescrita", "reescrita_curto"]

BLOCO_REESCRITA = (
    "\nPERGUNTA ATUAL (reescrita de forma completa a partir da conversa): {pergunta_atual}\n"
    "Use o histórico da conversa só para entender a pergunta. "
    "Responda à PERGUNTA ATUAL usando o contexto."
)
prompt_reescrita = ChatPromptTemplate.from_messages(
    [("system", SISTEMA_PROMPT_RAG + BLOCO_REESCRITA), ("placeholder", "{messages}")]
)


# Mesmos parâmetros de construir_grafo (agent/graph.py).
token_trimmer = trim_messages(
    max_tokens=10,
    strategy="last",
    token_counter=len,
    start_on="human",
    include_system=True,
)


def carregar_itens(ids: list[str]) -> list[dict]:
    todos = {}
    for nome in ("perguntas.json", "perguntas_heldout.json"):
        dados = json.loads((RAIZ / "eval" / nome).read_text(encoding="utf-8"))
        if isinstance(dados, dict):
            dados = dados["perguntas"]
        todos.update({i["id"]: i for i in dados})
    faltando = [i for i in ids if i not in todos]
    if faltando:
        sys.exit(f"ids não encontrados: {faltando}")
    return [todos[i] for i in ids]


def reescrever(llm_reescrita, mensagens: list) -> str:
    """Como o grafo: qualquer falha na reescrita cai para a pergunta original."""
    pergunta = str(mensagens[-1].content)
    if not deve_reescrever(mensagens):
        return pergunta
    try:
        historico = montar_historico_textual(mensagens)
        resposta = llm_reescrita.invoke(
            [
                SystemMessage(content=INSTRUCAO_REESCRITA),
                HumanMessage(content=f"Histórico:\n{historico}\n\nÚltima pergunta: {pergunta}"),
            ]
        )
        return limpar_reescrita(resposta.content, pergunta)
    except Exception as e:
        print(f"  (falha na reescrita, usando a pergunta original: {e!r})")
        return pergunta


def recuperar(retriever, k_contexto: int, pergunta_busca: str) -> list:
    return selecionar(retriever.invoke(pergunta_busca), k_contexto)


def eh_recusa(texto: str) -> bool:
    return MARCA_RECUSA in normalizar(texto)


def preparar(variante: str, mensagens: list, contexto: str, pergunta_busca: str) -> tuple:
    """Devolve (prompt, entrada) da variante."""
    if variante == "atual":
        return prompt_rag_academico, {"messages": mensagens, "contexto": contexto}
    recorte = mensagens
    if variante == "reescrita_curto":
        recorte = ultimas_trocas(sem_recusas(mensagens, eh_recusa), 1)
    entrada = {"messages": recorte, "contexto": contexto, "pergunta_atual": pergunta_busca}
    return prompt_reescrita, entrada


def invocar(variante: str, llm, mensagens: list, contexto: str, pergunta_busca: str) -> str:
    prompt, entrada = preparar(variante, mensagens, contexto, pergunta_busca)
    return extrair_texto((prompt | llm).invoke(entrada).content)


def prompt_formatado(variante: str, mensagens: list, contexto: str, pergunta_busca: str) -> list:
    prompt, entrada = preparar(variante, mensagens, contexto, pergunta_busca)
    return [
        {"papel": m.type, "conteudo": extrair_texto(m.content)}
        for m in prompt.format_messages(**entrada)
    ]


def montar_historico_da_conversa(item, llm, llm_reescrita, retriever, k_contexto, pausa) -> list:
    """Responde às mensagens anteriores (variante atual) e devolve o histórico acumulado."""
    mensagens: list = []
    for texto in item.get("conversa") or []:
        mensagens.append(HumanMessage(content=texto))
        recorte = token_trimmer.invoke(mensagens)
        busca = reescrever(llm_reescrita, recorte)
        time.sleep(pausa)
        contexto = montar_contexto(recuperar(retriever, k_contexto, busca))
        resposta = invocar("atual", llm, recorte, contexto, busca)
        mensagens.append(AIMessage(content=resposta))
        time.sleep(pausa)
    return mensagens


def amostrar(item, variante, llm, mensagens, contexto, busca) -> dict:
    try:
        resposta = invocar(variante, llm, mensagens, contexto, busca)
    except Exception as e:  # um erro de API não aborta o lote
        return {"resposta": "", "passou": False, "recusou": False, "erro": repr(e)}
    passou, _ = julgar(item, resposta, False)
    recusou = eh_recusa(resposta)
    return {"resposta": resposta, "passou": passou, "recusou": recusou, "erro": None}


def diagnosticar_item(item, args, llm, llm_reescrita, retriever, k_contexto) -> dict:
    try:
        mensagens = montar_historico_da_conversa(
            item, llm, llm_reescrita, retriever, k_contexto, args.pausa
        )
    except Exception as e:  # erro no histórico: registra e segue para o próximo item
        print(f"\n=== {item['id']}: erro no histórico da conversa: {e!r}")
        return {"id": item["id"], "pergunta": item["pergunta"], "erro": repr(e), "variantes": {}}
    mensagens.append(HumanMessage(content=item["pergunta"]))
    mensagens = token_trimmer.invoke(mensagens)
    busca = reescrever(llm_reescrita, mensagens)
    time.sleep(args.pausa)
    try:
        documentos = recuperar(retriever, k_contexto, busca)
    except Exception as e:  # erro na busca: registra e segue para o próximo item
        print(f"\n=== {item['id']}: erro na busca: {e!r}")
        return {"id": item["id"], "pergunta": item["pergunta"], "pergunta_reescrita": busca,
                "erro": repr(e), "variantes": {}}
    contexto = montar_contexto(documentos)
    fontes = [nome_fonte(d.metadata) for d in documentos]
    print(f"\n=== {item['id']}\n  pergunta:   {item['pergunta']}\n  reescrita:  {busca}")
    print(f"  fontes:     {fontes}")

    resultado = {
        "id": item["id"],
        "pergunta": item["pergunta"],
        "pergunta_reescrita": busca,
        "fontes": fontes,
        "variantes": {},
    }
    for variante in args.variantes:
        amostras = []
        primeiro_prompt = prompt_formatado(variante, mensagens, contexto, busca)
        for _ in range(args.n):
            amostras.append(amostrar(item, variante, llm, mensagens, contexto, busca))
            time.sleep(args.pausa)
        resultado["variantes"][variante] = {
            "prompt_primeira_chamada": primeiro_prompt,
            "amostras": amostras,
        }
        print(f"  {variante}: {resumo(amostras)}")
    return resultado


def contar(amostras: list[dict], campo: str) -> int:
    return sum(1 for a in amostras if a[campo])


def resumo(amostras: list[dict]) -> str:
    """Amostras com erro saem do denominador."""
    erros = contar(amostras, "erro")
    v = len(amostras) - erros
    return (f"passou {contar(amostras, 'passou')}/{v}, recusou {contar(amostras, 'recusou')}/{v}, "
            f"erros {erros}")


def imprimir_tabela(resultados: list[dict], variantes: list[str]) -> None:
    print("\n" + "item".ljust(30) + "".join(v.ljust(44) for v in variantes))
    totais = {v: [] for v in variantes}
    for r in (r for r in resultados if r["variantes"]):
        linha = r["id"].ljust(30)
        for v in variantes:
            am = r["variantes"][v]["amostras"]
            totais[v].extend(am)
            linha += resumo(am).ljust(44)
        print(linha)
    print("TOTAL".ljust(30) + "".join(resumo(t).ljust(44) for t in totais.values()))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ids", nargs="+", default=IDS_PADRAO)
    ap.add_argument("--n", type=int, default=5, help="repetições por variante")
    ap.add_argument("--variantes", nargs="+", default=VARIANTES, choices=VARIANTES)
    ap.add_argument("--pausa", type=float, default=4.0, help="segundos entre chamadas ao Gemini")
    ap.add_argument("--saida", default=None)
    args = ap.parse_args()
    saida = args.saida or str(
        RAIZ / "eval" / f"resultados-diag-acompanhamento-{datetime.now():%Y%m%d-%H%M%S}.json"
    )

    itens = carregar_itens(args.ids)
    embeddings = HuggingFaceEmbeddings(model_name="BAAI/bge-m3")
    qdrant = QdrantVectorStore.from_existing_collection(
        embedding=embeddings,
        collection_name="cacic_docs",
        url=os.getenv("QDRANT_URL", "http://qdrant:6333"),
    )
    k_busca = int(os.getenv("RAG_K_BUSCA", 8))
    k_contexto = int(os.getenv("RAG_K_CONTEXTO", 5))
    retriever = qdrant.as_retriever(search_kwargs={"k": k_busca})
    llm = instanciar_gemini()
    llm_reescrita = instanciar_gemini(max_output_tokens=60)

    resultados = []
    for item in itens:
        resultados.append(diagnosticar_item(item, args, llm, llm_reescrita, retriever, k_contexto))
        # grava a cada item, para não perder o lote se algo quebrar mais adiante
        Path(saida).write_text(json.dumps(resultados, ensure_ascii=False, indent=2), encoding="utf-8")
    imprimir_tabela(resultados, args.variantes)
    print(f"\nResultado salvo em {saida}")


if __name__ == "__main__":
    main()
