from eval.avaliar import classificar_dado


def test_evento_padrao_vira_texto():
    assert classificar_dado(None, '"ola"') == ("texto", "ola")
    assert classificar_dado("message", '"ola"') == ("texto", "ola")


def test_erros():
    for ev in ("error", "cota", "ocupado", "limite", "bloqueado"):
        assert classificar_dado(ev, '"msg"')[0] == "erro"


def test_outros_eventos_ignorados():
    for ev in ("fontes", "reset"):
        assert classificar_dado(ev, '"x"')[0] == "ignorar"
    assert classificar_dado(None, '["a"]')[0] == "ignorar"
