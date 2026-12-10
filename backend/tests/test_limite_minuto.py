from api.limite_minuto import LimitePorMinuto


class Relogio:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_janela_desliza():
    r = Relogio()
    lim = LimitePorMinuto(3, relogio=r)
    assert lim.tentar() and lim.tentar() and lim.tentar()
    assert not lim.tentar()
    r.t = 59
    assert not lim.tentar()
    r.t = 60
    assert lim.tentar()


def test_peso_conta_e_rejeitada_nao_registra():
    r = Relogio()
    lim = LimitePorMinuto(3, relogio=r)
    assert lim.tentar(2)
    assert not lim.tentar(2)  # 2 + 2 > 3, não registra
    assert lim.tentar(1)


def test_zero_desliga():
    lim = LimitePorMinuto(0, relogio=Relogio())
    assert all(lim.tentar(2) for _ in range(100))


def test_devolver_libera_vaga():
    lim = LimitePorMinuto(2, relogio=Relogio())
    assert lim.tentar(2)
    assert not lim.tentar(1)
    lim.devolver(2)
    assert lim.tentar(2)
