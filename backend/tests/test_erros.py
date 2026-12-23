from api.erros import eh_erro_de_cota, peso_da_mensagem


class ErroComCodigo(Exception):
    def __init__(self, msg, code):
        super().__init__(msg)
        self.code = code


def test_codigo_429():
    assert eh_erro_de_cota(ErroComCodigo("falhou", 429))


def test_mensagem_resource_exhausted_e_quota():
    assert eh_erro_de_cota(Exception("RESOURCE_EXHAUSTED: algo"))
    assert eh_erro_de_cota(Exception("You exceeded your current quota"))
    assert eh_erro_de_cota(Exception("429 Too Many Requests"))


def test_causa_encadeada():
    try:
        try:
            raise ErroComCodigo("x", 429)
        except Exception as e:
            raise RuntimeError("envoltorio") from e
    except RuntimeError as final:
        assert eh_erro_de_cota(final)


def test_outros_erros_nao_sao_cota():
    assert not eh_erro_de_cota(Exception("503 Service Unavailable: high demand"))
    assert not eh_erro_de_cota(TimeoutError("timeout"))
    assert not eh_erro_de_cota(Exception("porta 14290 fechada"))
    assert not eh_erro_de_cota(None)


def test_peso():
    assert peso_da_mensagem(0) == 1
    assert peso_da_mensagem(2) == 2
