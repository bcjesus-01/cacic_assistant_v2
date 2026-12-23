"""Apaga dados pessoais vencidos conforme os prazos de `retencao.py` (LGPD).

Uso (dentro do contêiner do backend, que já tem DATABASE_URL):
  docker compose exec -T backend python limpar_dados.py --dry-run   # só mostra quantas linhas
  docker compose exec -T backend python limpar_dados.py             # apaga, numa transação
(no notebook com Compose v1, `docker-compose` no lugar de `docker compose`).

Tudo roda numa única transação: se algo falhar, nada é apagado. Tabelas que ainda não existem
(ex.: feedback antes do primeiro voto) são ignoradas. Os prazos vêm de variáveis RETENCAO_*
(ver retencao.py; 0 = não apagar aquela categoria).

Agendar no cron do host (todo dia às 03:30; ajuste o caminho do projeto):
  30 3 * * * cd /caminho/cacic_assistant_v2 && docker compose exec -T backend python limpar_dados.py >> /var/log/cacic_limpeza.log 2>&1
"""

import argparse
import os
import sys
from datetime import datetime

import psycopg

from retencao import FUSO, gerar_limpezas, prazos_do_env


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Apaga dados vencidos (retenção LGPD).")
    ap.add_argument("--dry-run", action="store_true", help="só conta, não apaga")
    args = ap.parse_args(argv)

    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        print("DATABASE_URL não definida.", file=sys.stderr)
        return 2
    prazos = prazos_do_env(dict(os.environ))
    limpezas = gerar_limpezas(prazos, datetime.now(FUSO))
    print("Prazos (dias, 0 = não apagar):", prazos)

    with psycopg.connect(dsn) as conn:  # sai do bloco sem erro = commit; com erro = rollback
        for lp in limpezas:
            existe = conn.execute("SELECT to_regclass(%s)", (lp.tabela,)).fetchone()[0]
            if existe is None:
                print(f"{lp.nome}: tabela inexistente, ignorada")
                continue
            if args.dry_run:
                n = conn.execute(lp.sql_contar, lp.params).fetchone()[0]
                print(f"{lp.nome}: {n} linha(s) seriam apagadas")
            else:
                n = conn.execute(lp.sql_apagar, lp.params).rowcount
                print(f"{lp.nome}: {n} linha(s) apagadas")
        if args.dry_run:
            conn.rollback()
    return 0


if __name__ == "__main__":
    sys.exit(main())
