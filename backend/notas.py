"""Notas curadas da base de conhecimento (pasta conhecimento/, editável no Obsidian).

Cada nota tem um frontmatter simples (entre linhas '---' no topo) e um corpo dividido em
seções por linhas '---', no mesmo formato de curados.py: cada seção vira um trecho de busca.
Os wikilinks do Obsidian ([[CET-084]] ou [[CET-084|CET 084 – Projeto e Análise de Algoritmos]])
viram texto simples, para o modelo não ver colchetes.

Módulo puro (sem dependência nova): o frontmatter aceita só o subconjunto de YAML usado nas
notas — 'chave: valor', 'chave: []' e listas em bloco ('chave:' seguida de linhas '  - item').
"""

import re
from dataclasses import dataclass, field

from curados import secoes_markdown

CODIGO = re.compile(r"^[A-Z]{3} \d{3}$")
_WIKILINK = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")
_CODIGO_NO_LINK = re.compile(r"^([A-Z]{3})-(\d{3})$")


@dataclass
class Nota:
    meta: dict
    secoes: list[str] = field(default_factory=list)


def _valor(bruto: str):
    v = bruto.strip()
    if v == "[]":
        return []
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    if re.fullmatch(r"-?\d+", v):
        return int(v)
    return v


def ler_frontmatter(bloco: str) -> dict:
    """Lê o subconjunto de YAML das notas. Linha fora do formato gera ValueError."""
    meta: dict = {}
    lista_atual = None
    for n, linha in enumerate(bloco.splitlines(), 1):
        if not linha.strip():
            continue
        item = re.match(r"^\s+-\s+(.*)$", linha)
        if item:
            if lista_atual is None:
                raise ValueError(f"linha {n}: item de lista sem chave: {linha!r}")
            meta[lista_atual].append(_valor(item.group(1)))
            continue
        par = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", linha)
        if not par:
            raise ValueError(f"linha {n}: formato não reconhecido: {linha!r}")
        chave, resto = par.groups()
        if resto.strip():
            meta[chave] = _valor(resto)
            lista_atual = None
        else:
            meta[chave] = []
            lista_atual = chave
    return meta


def separar_frontmatter(texto: str) -> tuple[dict, str]:
    """Devolve (metadados, corpo). Sem frontmatter, metadados vazios e o texto inteiro."""
    m = re.match(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", texto, re.S)
    if not m:
        return {}, texto
    return ler_frontmatter(m.group(1)), texto[m.end():]


def desfazer_wikilinks(texto: str) -> str:
    """[[X|apelido]] -> apelido; [[CET-084]] -> CET 084; [[Outra nota]] -> Outra nota."""

    def troca(m: re.Match) -> str:
        alvo, apelido = m.group(1).strip(), m.group(2)
        if apelido:
            return apelido.strip()
        codigo = _CODIGO_NO_LINK.match(alvo)
        return f"{codigo.group(1)} {codigo.group(2)}" if codigo else alvo

    return _WIKILINK.sub(troca, texto)


def ler_nota(texto: str) -> Nota:
    meta, corpo = separar_frontmatter(texto)
    return Nota(meta=meta, secoes=[desfazer_wikilinks(s) for s in secoes_markdown(corpo)])
