"""Limite global por minuto (janela deslizante), para respeitar o RPM da cota do Gemini.

Fica em memória: vale por processo (hoje há um worker uvicorn). Com mais workers, cada um
teria a sua janela e o limite efetivo seria multiplicado.
"""

import time
from collections import deque
from collections.abc import Callable


class LimitePorMinuto:
    def __init__(
        self,
        limite: int,
        janela: float = 60.0,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self.limite = limite  # 0 ou negativo desliga
        self.janela = janela
        self._relogio = relogio
        self._eventos: deque[tuple[float, int]] = deque()
        self._total = 0

    def _expirar(self, agora: float) -> None:
        while self._eventos and agora - self._eventos[0][0] >= self.janela:
            self._total -= self._eventos.popleft()[1]

    def tentar(self, peso: int = 1) -> bool:
        """Registra o peso e devolve True se couber na janela; senão não registra e devolve False."""
        if self.limite <= 0:
            return True
        agora = self._relogio()
        self._expirar(agora)
        if self._total + peso > self.limite:
            return False
        self._eventos.append((agora, peso))
        self._total += peso
        return True

    def devolver(self, peso: int = 1) -> None:
        """Desfaz um `tentar` cuja mensagem não chegou ao modelo (ex.: bloqueio por IP/teto).
        Remove o registro mais recente com esse peso, se ainda estiver na janela."""
        for i in range(len(self._eventos) - 1, -1, -1):
            if self._eventos[i][1] == peso:
                del self._eventos[i]
                self._total -= peso
                return
