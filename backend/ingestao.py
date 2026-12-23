"""Ingestão das notas Markdown (vault do Obsidian em conhecimento/) no índice.

Módulo puro (sem langchain): devolve pares (texto, metadata) e quem indexa monta os Documents.
"""

from pathlib import Path

from notas import ler_nota

CAMPOS_OPCIONAIS = ("codigo", "matriz", "fonte_oficial")

# PDFs que as notas substituem (fluxograma e os RESULTADO_* de cada disciplina): numa
# reindexação completa eles não voltam ao índice.
SUBSTITUIDOS_POR_NOTAS = ("Fluxograma de Ciência da Computação.pdf",)
PREFIXO_RESULTADO = "RESULTADO_"


def substituido_por_nota(nome_pdf: str) -> bool:
    nome = Path(nome_pdf).name
    return nome in SUBSTITUIDOS_POR_NOTAS or (
        nome.startswith(PREFIXO_RESULTADO) and nome.lower().endswith(".pdf")
    )


def fonte_da_nota(caminho_nota, raiz_repo) -> str:
    """Caminho relativo à raiz do repo, com '/' (ex.: 'conhecimento/disciplinas/CET-089.md')."""
    relativo = Path(caminho_nota).resolve().relative_to(Path(raiz_repo).resolve())
    return relativo.as_posix()


def eh_nota(texto: str) -> bool:
    """Nota = Markdown com frontmatter que tem 'titulo' (o FAQ e outros .md não têm)."""
    if not texto.lstrip("﻿").startswith("---"):
        return False
    try:
        return bool(ler_nota(texto).meta.get("titulo"))
    except ValueError:
        return False


def trechos_da_nota(texto: str, fonte: str) -> list[tuple[str, dict]]:
    """Um trecho por seção da nota, com a metadata do frontmatter que interessa à busca."""
    nota = ler_nota(texto)
    meta = {"fonte": fonte}
    for chave in ("titulo", "tipo", *CAMPOS_OPCIONAIS):
        if nota.meta.get(chave):
            meta[chave] = nota.meta[chave]
    return [(secao, dict(meta)) for secao in nota.secoes]


def listar_notas(pasta) -> list[Path]:
    """Todos os .md de `pasta` (recursivo, ordenados) que são notas. Pasta inexistente: erro."""
    pasta = Path(pasta)
    if not pasta.is_dir():
        raise FileNotFoundError(f"pasta de notas não encontrada: {pasta}")
    return [p for p in sorted(pasta.rglob("*.md")) if eh_nota(p.read_text(encoding="utf-8"))]


def comparar_notas(manifesto: dict, atuais: dict) -> dict:
    """Compara {fonte: hash} do manifesto com {fonte: hash} do disco (só notas)."""
    antigos = {k: v for k, v in manifesto.items() if "/" in k}
    return {
        "novos": sorted(set(atuais) - set(antigos)),
        "mudaram": sorted(k for k in set(atuais) & set(antigos) if atuais[k] != antigos[k]),
        "removidos": sorted(set(antigos) - set(atuais)),
    }
