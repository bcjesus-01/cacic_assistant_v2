"""Retenção de dados (LGPD): gera os comandos SQL de limpeza a partir dos prazos. Módulo puro
(sem banco), testado; quem executa é `limpar_dados.py`.

Prazos PROPOSTOS (o Bruno decide os finais), em dias, por variável de ambiente; 0 = não apagar:
  RETENCAO_USO_DIARIO_DIAS=30        uso_diario (IP em texto)
  RETENCAO_FEEDBACK_DIAS=180         feedback
  RETENCAO_SEM_RESPOSTA_DIAS=180     perguntas_sem_resposta
  RETENCAO_HISTORICO_DIAS=90         histórico do LangGraph (checkpoints)

O histórico não tem coluna de data, mas cada checkpoint guarda `ts` (ISO 8601, UTC) dentro do
JSONB `checkpoint`. Uma conversa (thread_id) expira quando o checkpoint MAIS RECENTE dela é
mais antigo que o prazo, ou seja, só some conversa inativa por todo o prazo.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

FUSO = ZoneInfo("America/Bahia")

PADROES = {
    "RETENCAO_USO_DIARIO_DIAS": 30,
    "RETENCAO_FEEDBACK_DIAS": 180,
    "RETENCAO_SEM_RESPOSTA_DIAS": 180,
    "RETENCAO_HISTORICO_DIAS": 90,
}

_CONVERSAS_EXPIRADAS = (
    "thread_id IN (SELECT thread_id FROM checkpoints GROUP BY thread_id "
    "HAVING MAX((checkpoint->>'ts')::timestamptz) < %s)"
)


@dataclass(frozen=True)
class Limpeza:
    nome: str
    tabela: str
    where: str
    params: tuple

    @property
    def sql_apagar(self) -> str:
        return f"DELETE FROM {self.tabela} WHERE {self.where}"

    @property
    def sql_contar(self) -> str:
        return f"SELECT count(*) FROM {self.tabela} WHERE {self.where}"


def prazos_do_env(env: dict[str, str]) -> dict[str, int]:
    """Lê os prazos (dias) do ambiente; ausente/vazio usa o padrão, inválido ou negativo falha."""
    prazos = {}
    for chave, padrao in PADROES.items():
        bruto = (env.get(chave) or "").strip()
        if not bruto:
            prazos[chave] = padrao
            continue
        try:
            dias = int(bruto)
        except ValueError:
            raise ValueError(f"{chave} deve ser inteiro (dias), recebido {bruto!r}") from None
        if dias < 0:
            raise ValueError(f"{chave} não pode ser negativo, recebido {dias}")
        prazos[chave] = dias
    return prazos


def gerar_limpezas(prazos: dict[str, int], agora: datetime) -> list[Limpeza]:
    """`agora` precisa ter fuso. Prazo 0 não gera comando. Ordem importa no histórico: o
    checkpoint é apagado por último, porque as outras duas tabelas o consultam para achar as
    conversas expiradas."""
    limpezas: list[Limpeza] = []

    def corte(chave: str) -> datetime:
        return agora - timedelta(days=prazos[chave])

    if prazos["RETENCAO_USO_DIARIO_DIAS"] > 0:
        dia_corte: date = corte("RETENCAO_USO_DIARIO_DIAS").astimezone(FUSO).date()
        limpezas.append(Limpeza("uso_diario", "uso_diario", "dia < %s", (dia_corte,)))
    if prazos["RETENCAO_FEEDBACK_DIAS"] > 0:
        limpezas.append(
            Limpeza("feedback", "feedback", "criado_em < %s", (corte("RETENCAO_FEEDBACK_DIAS"),))
        )
    if prazos["RETENCAO_SEM_RESPOSTA_DIAS"] > 0:
        limpezas.append(
            Limpeza(
                "perguntas_sem_resposta",
                "perguntas_sem_resposta",
                "criado_em < %s",
                (corte("RETENCAO_SEM_RESPOSTA_DIAS"),),
            )
        )
    if prazos["RETENCAO_HISTORICO_DIAS"] > 0:
        c = corte("RETENCAO_HISTORICO_DIAS")
        for tabela in ("checkpoint_writes", "checkpoint_blobs", "checkpoints"):
            limpezas.append(Limpeza(f"historico:{tabela}", tabela, _CONVERSAS_EXPIRADAS, (c,)))
    return limpezas
