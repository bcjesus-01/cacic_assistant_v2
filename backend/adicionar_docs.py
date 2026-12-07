"""Adiciona ou remove documentos da coleção existente, sem recriá-la.

Uso (a partir de backend/):
    uv run python adicionar_docs.py data/novo.pdf            # PDF: Markdown + divisão em trechos
    uv run python adicionar_docs.py ../docs/FAQ_CACIC.md     # Markdown curado: 1 trecho por seção '---'
    uv run python adicionar_docs.py ../conhecimento          # pasta: todas as notas .md (recursivo)
    uv run python adicionar_docs.py --remover "data/antigo.pdf"

É seguro rodar de novo no mesmo arquivo: os trechos antigos dele são removidos antes de
inserir os novos (a 'fonte' é "data/<nome do arquivo>", igual ao etl_pipeline.py; para
notas com frontmatter é o caminho relativo à raiz do repo, ex. "conhecimento/disciplinas/CET-089.md").
"""

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_qdrant import QdrantVectorStore
from langchain_text_splitters import RecursiveCharacterTextSplitter
from qdrant_client import QdrantClient, models

from curados import secoes_markdown
from ingestao import eh_nota, fonte_da_nota, trechos_da_nota
from regulamentos import DOCUMENTOS_POR_ARTIGO, secoes_por_artigo
from versionamento import calcular_hash, carregar_manifesto, salvar_manifesto

load_dotenv()
QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
COLLECTION_NAME = "cacic_docs"
MANIFESTO = "data/.manifesto_documentos.json"
RAIZ_REPO = Path(__file__).resolve().parent.parent


def fonte_de(caminho: str) -> str:
    if ler_se_nota(caminho) is not None:
        return fonte_da_nota(caminho, RAIZ_REPO)
    return f"data/{os.path.basename(caminho)}"


def expandir_argumentos(caminhos: list[str]) -> list[str]:
    """Pasta vira a lista (ordenada) de .md dentro dela, recursivo; arquivo segue como está."""
    arquivos: list[str] = []
    for caminho in caminhos:
        if os.path.isdir(caminho):
            arquivos.extend(str(p) for p in sorted(Path(caminho).rglob("*.md")))
        else:
            arquivos.append(caminho)
    return arquivos


def ler_se_nota(caminho: str) -> str | None:
    """Texto do arquivo se for uma nota (.md com frontmatter e 'titulo'); senão None."""
    if not caminho.lower().endswith(".md"):
        return None
    texto = Path(caminho).read_text(encoding="utf-8")
    return texto if eh_nota(texto) else None


def filtro_da_fonte(fonte: str) -> models.Filter:
    return models.Filter(
        must=[models.FieldCondition(key="metadata.fonte", match=models.MatchValue(value=fonte))]
    )


def remover_fonte(client: QdrantClient, fonte: str) -> int:
    filtro = filtro_da_fonte(fonte)
    quantos = client.count(COLLECTION_NAME, count_filter=filtro, exact=True).count
    if quantos:
        client.delete(COLLECTION_NAME, points_selector=models.FilterSelector(filter=filtro))
    return quantos


def carregar(caminho: str, fonte: str, chunker: RecursiveCharacterTextSplitter) -> list[Document]:
    if caminho.lower().endswith(".md"):
        texto = Path(caminho).read_text(encoding="utf-8")
        if eh_nota(texto):  # nota do vault: um trecho por seção, metadata do frontmatter
            notas = [Document(page_content=t, metadata=m) for t, m in trechos_da_nota(texto, fonte)]
            return chunker.split_documents(notas)
        secoes = [Document(page_content=s, metadata={"fonte": fonte}) for s in secoes_markdown(texto)]
        return chunker.split_documents(secoes)  # só divide as seções maiores que o limite
    import pymupdf4llm

    texto = pymupdf4llm.to_markdown(caminho)
    if os.path.basename(caminho) in DOCUMENTOS_POR_ARTIGO:
        # Resolução/edital/regimento: divide por artigo/seção antes do chunker (ver
        # regulamentos.py) — mesma ideia do `.md` curado acima, aplicada aos PDFs regulatórios.
        secoes = [Document(page_content=s, metadata={"fonte": fonte}) for s in secoes_por_artigo(texto)]
        return chunker.split_documents(secoes)
    return chunker.split_documents([Document(page_content=texto, metadata={"fonte": fonte})])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("arquivos", nargs="*", help="PDFs, .md ou pastas (todos os .md dentro) a adicionar")
    ap.add_argument("--remover", action="append", default=[], metavar="FONTE",
                    help='remove os trechos de uma fonte (ex.: "data/antigo.pdf")')
    args = ap.parse_args()
    if not args.arquivos and not args.remover:
        ap.error("informe arquivos para adicionar ou --remover FONTE")

    client = QdrantClient(url=QDRANT_URL)
    if not client.collection_exists(COLLECTION_NAME):
        sys.exit(f"A coleção '{COLLECTION_NAME}' não existe. Rode o etl_pipeline.py uma vez.")

    manifesto = carregar_manifesto(MANIFESTO)
    arquivos = expandir_argumentos(args.arquivos)
    for caminho in args.arquivos:
        if not os.path.exists(caminho):
            sys.exit(f"Erro: '{caminho}' não existe.")
        if os.path.isdir(caminho) and not any(a.startswith(caminho) for a in arquivos):
            sys.exit(f"Erro: nenhum .md em '{caminho}'; nada a indexar.")

    for fonte in args.remover:
        print(f"-> Removidos {remover_fonte(client, fonte)} trechos de {fonte}")
        manifesto.pop(fonte if fonte.startswith("conhecimento/") else os.path.basename(fonte), None)

    chunker = RecursiveCharacterTextSplitter(
        chunk_size=1500, chunk_overlap=150, separators=["\n\n", "\n", " ", ""]
    )
    documentos: list[Document] = []
    for caminho in arquivos:
        fonte = fonte_de(caminho)
        removidos = remover_fonte(client, fonte)  # reexecução não duplica
        blocos = carregar(caminho, fonte, chunker)
        print(f"-> {caminho}: {len(blocos)} trechos (substituiu {removidos})")
        documentos.extend(blocos)
        # notas: a chave é a fonte relativa (nomes como CET-089.md não colidem com data/)
        chave = fonte if fonte.startswith("conhecimento/") else os.path.basename(caminho)
        manifesto[chave] = calcular_hash(caminho)

    if documentos:
        embeddings = HuggingFaceEmbeddings(model_name="BAAI/bge-m3")
        QdrantVectorStore(
            client=client, collection_name=COLLECTION_NAME, embedding=embeddings
        ).add_documents(documentos)

    if arquivos or args.remover:
        salvar_manifesto(MANIFESTO, manifesto)
    print(f"Concluído: {len(documentos)} trechos adicionados.")


if __name__ == "__main__":
    main()
