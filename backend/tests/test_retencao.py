from datetime import date, datetime, timedelta

import pytest

from retencao import FUSO, PADROES, gerar_limpezas, prazos_do_env

AGORA = datetime(2026, 12, 9, 12, 0, tzinfo=FUSO)


def test_padroes_quando_env_vazio():
    assert prazos_do_env({}) == PADROES
    assert PADROES == {
        "RETENCAO_USO_DIARIO_DIAS": 10,
        "RETENCAO_FEEDBACK_DIAS": 60,
        "RETENCAO_SEM_RESPOSTA_DIAS": 60,
        "RETENCAO_HISTORICO_DIAS": 90,
    }


def test_env_sobrescreve():
    p = prazos_do_env({"RETENCAO_FEEDBACK_DIAS": "10", "RETENCAO_HISTORICO_DIAS": " 5 "})
    assert p["RETENCAO_FEEDBACK_DIAS"] == 10
    assert p["RETENCAO_HISTORICO_DIAS"] == 5


@pytest.mark.parametrize("v", ["abc", "-1", "1.5"])
def test_env_invalido(v):
    with pytest.raises(ValueError):
        prazos_do_env({"RETENCAO_FEEDBACK_DIAS": v})


def test_comandos_padrao():
    ls = gerar_limpezas(dict(PADROES), AGORA)
    assert [lp.nome for lp in ls] == [
        "uso_diario",
        "feedback",
        "perguntas_sem_resposta",
        "historico:checkpoint_writes",
        "historico:checkpoint_blobs",
        "historico:checkpoints",
    ]
    uso = ls[0]
    assert uso.sql_apagar == "DELETE FROM uso_diario WHERE dia < %s"
    assert uso.params == (date(2026, 11, 29),)
    assert ls[1].params == (AGORA - timedelta(days=60),)
    assert ls[2].params == (AGORA - timedelta(days=60),)
    assert ls[1].sql_contar == "SELECT count(*) FROM feedback WHERE criado_em < %s"
    # checkpoints por último: as outras tabelas o consultam
    assert ls[-1].tabela == "checkpoints"
    assert ls[-1].params == (AGORA - timedelta(days=90),)
    assert "MAX((checkpoint->>'ts')::timestamptz) < %s" in ls[-1].sql_apagar


def test_prazo_zero_nao_apaga():
    p = dict(PADROES)
    p["RETENCAO_HISTORICO_DIAS"] = 0
    p["RETENCAO_USO_DIARIO_DIAS"] = 0
    assert [lp.nome for lp in gerar_limpezas(p, AGORA)] == ["feedback", "perguntas_sem_resposta"]
    assert gerar_limpezas({k: 0 for k in PADROES}, AGORA) == []
