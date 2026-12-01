from pathlib import Path

import pytest

from notas import CODIGO, desfazer_wikilinks, ler_frontmatter, ler_nota, separar_frontmatter

BASE = Path(__file__).resolve().parents[2] / "conhecimento"
LIMITE = 1500

NOTA = """---
titulo: "CET 089 – Teoria da Computação"
codigo: "CET 089"
carga_horaria: 60
pre_requisitos:
  - "CET 074"
  - "CET 084"
matrizes: []
---

Disciplina: CET 089 – Teoria da Computação

Pré-requisitos: [[CET-074|CET 074 – Álgebra Abstrata]], [[CET-084]].

---

Disciplina: CET 089 – Teoria da Computação

## Ementa
"""


def test_le_frontmatter_e_secoes():
    nota = ler_nota(NOTA)
    assert nota.meta == {
        "titulo": "CET 089 – Teoria da Computação",
        "codigo": "CET 089",
        "carga_horaria": 60,
        "pre_requisitos": ["CET 074", "CET 084"],
        "matrizes": [],
    }
    assert len(nota.secoes) == 2
    assert "CET 074 – Álgebra Abstrata, CET 084." in nota.secoes[0]


def test_sem_frontmatter_devolve_texto_inteiro():
    assert separar_frontmatter("A\n---\nB") == ({}, "A\n---\nB")


def test_frontmatter_invalido_gera_erro():
    with pytest.raises(ValueError):
        ler_frontmatter("  - item sem chave")
    with pytest.raises(ValueError):
        ler_frontmatter("isto não é chave valor")


def test_wikilinks_viram_texto():
    assert desfazer_wikilinks("ver [[CET-084]] e [[CET-058|Compiladores]]") == "ver CET 084 e Compiladores"
    assert desfazer_wikilinks("[[Matriz 2023]]") == "Matriz 2023"


# ---------- validação das notas reais (pasta conhecimento/ fora do git por enquanto) ----------
DISCIPLINAS = sorted((BASE / "disciplinas").glob("*.md")) if BASE.exists() else []
MATRIZES = sorted((BASE / "matriz").glob("*.md")) if BASE.exists() else []
pular = pytest.mark.skipif(not DISCIPLINAS, reason="conhecimento/disciplinas ausente")


def _notas():
    return {p.name: ler_nota(p.read_text(encoding="utf-8")) for p in DISCIPLINAS}


@pular
def test_codigos_no_formato_e_sem_repeticao():
    codigos = [n.meta["codigo"] for n in _notas().values()]
    assert all(CODIGO.match(c) for c in codigos), [c for c in codigos if not CODIGO.match(c)]
    assert len(codigos) == len(set(codigos)), "código repetido entre notas"


@pular
def test_nome_do_arquivo_bate_com_o_codigo():
    for nome, nota in _notas().items():
        assert nome == nota.meta["codigo"].replace(" ", "-") + ".md"


@pular
def test_pre_requisitos_existem_na_base():
    notas = _notas()
    codigos = {n.meta["codigo"] for n in notas.values()}
    faltando = {
        n.meta["codigo"]: p for n in notas.values() for p in n.meta["pre_requisitos"] if p not in codigos
    }
    assert not faltando


@pular
def test_toda_secao_se_identifica_e_cabe_num_trecho():
    for nome, nota in _notas().items():
        cabecalho = f"Disciplina: {nota.meta['titulo']}"
        for s in nota.secoes:
            assert s.startswith(cabecalho), (nome, s[:80])
            assert len(s) <= LIMITE, (nome, len(s))
            assert "[[" not in s, (nome, s[:80])


@pytest.mark.skipif(not MATRIZES, reason="conhecimento/matriz ausente")
def test_matrizes_cabem_num_trecho():
    for p in MATRIZES:
        nota = ler_nota(p.read_text(encoding="utf-8"))
        assert nota.meta["tipo"] == "matriz"
        for s in nota.secoes:
            assert s.startswith("Matriz curricular"), (p.name, s[:80])
            assert len(s) <= LIMITE, (p.name, len(s))
