from pathlib import Path

import pytest

from ingestao import comparar_notas, eh_nota, listar_notas, fonte_da_nota, substituido_por_nota, trechos_da_nota

NOTA = """---
titulo: "CET 089 – Teoria da Computação"
tipo: disciplina
codigo: "CET 089"
fonte_oficial: "Fluxograma"
---

Disciplina: CET 089. Pré-requisito: [[CET-074]].

---

Ementa: máquinas de Turing.
"""


def test_um_trecho_por_secao_com_metadata():
    trechos = trechos_da_nota(NOTA, "conhecimento/disciplinas/CET-089.md")
    assert len(trechos) == 2
    texto, meta = trechos[0]
    assert "CET 074" in texto and "[[" not in texto
    assert meta == {
        "fonte": "conhecimento/disciplinas/CET-089.md",
        "titulo": "CET 089 – Teoria da Computação",
        "tipo": "disciplina",
        "codigo": "CET 089",
        "fonte_oficial": "Fluxograma",
    }


def test_metadata_omite_campos_ausentes():
    nota = '---\ntitulo: "Matriz 2023"\ntipo: matriz\nmatriz: 2023\n---\n\nTexto.\n'
    (_, meta), = trechos_da_nota(nota, "f.md")
    assert meta["matriz"] == 2023
    assert "codigo" not in meta and "fonte_oficial" not in meta


def test_metadata_de_cada_trecho_e_independente():
    trechos = trechos_da_nota(NOTA, "f.md")
    trechos[0][1]["x"] = 1
    assert "x" not in trechos[1][1]


def test_fonte_da_nota_relativa_com_barra(tmp_path: Path):
    nota = tmp_path / "conhecimento" / "disciplinas" / "CET-089.md"
    nota.parent.mkdir(parents=True)
    nota.touch()
    assert fonte_da_nota(nota, tmp_path) == "conhecimento/disciplinas/CET-089.md"


def test_substituidos_por_notas():
    assert substituido_por_nota("Fluxograma de Ciência da Computação.pdf")
    assert substituido_por_nota("data/RESULTADO_Compiladores.pdf")
    assert not substituido_por_nota("regimento.pdf")
    assert not substituido_por_nota("calendario_academico.pdf")


def test_eh_nota():
    assert eh_nota(NOTA)
    assert not eh_nota("# FAQ\n\nPergunta\n\n---\n\nResposta\n")
    assert not eh_nota("---\nsem: titulo\n---\n\ncorpo")


def test_comparar_notas():
    manifesto = {"a.pdf": "1", "conhecimento/x.md": "1", "conhecimento/y.md": "1", "conhecimento/z.md": "1"}
    atuais = {"conhecimento/x.md": "1", "conhecimento/y.md": "2", "conhecimento/w.md": "9"}
    assert comparar_notas(manifesto, atuais) == {
        "novos": ["conhecimento/w.md"],
        "mudaram": ["conhecimento/y.md"],
        "removidos": ["conhecimento/z.md"],
    }


def test_listar_notas(tmp_path: Path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "n.md").write_text(NOTA, encoding="utf-8")
    (tmp_path / "faq.md").write_text("# faq\n", encoding="utf-8")
    assert [p.name for p in listar_notas(tmp_path)] == ["n.md"]
    with pytest.raises(FileNotFoundError):
        listar_notas(tmp_path / "nao-existe")
