#!/usr/bin/env bash
# Teste de restauração: restaura um backup (pasta AAAA-MM-DD criada por backup.sh) em contêineres
# TEMPORÁRIOS (postgres e qdrant próprios, nomes e porta próprios), confere contagens e remove
# tudo. Não toca nos dados atuais (./pgdata, ./qdrant_data).
#
# Uso: scripts/restaurar_backup.sh PASTA_DO_BACKUP [--manter]
#   --manter  deixa os contêineres de teste de pé para inspeção.
# Env: PG_IMAGEM (padrão postgres:15), QDRANT_IMAGEM (padrão qdrant/qdrant:v1.19.2, as do compose),
#      QDRANT_PORTA_TESTE (padrão 16333, só em 127.0.0.1), QDRANT_COLECAO (padrão cacic_docs).
#
# RESTAURAR POR CIMA DA PRODUÇÃO é um passo MANUAL e deliberado, que este script não faz:
#   1. docker compose stop backend            (para de gravar)
#   2. Postgres: docker compose exec -T postgres pg_restore -U postgres -d cacic_db --clean --if-exists --no-owner < PASTA/postgres.dump
#   3. Qdrant: enviar o snapshot com POST /collections/cacic_docs/snapshots/upload?priority=snapshot
#      (multipart, campo "snapshot"), a partir de um contêiner na mesma rede, ou reindexar.
#   4. docker compose start backend
# Faça antes um backup novo do estado atual e rode este teste com o backup que vai usar.
set -euo pipefail

BACKUP="${1:-}"
[ -n "$BACKUP" ] && [ -d "$BACKUP" ] || { echo "Uso: $0 PASTA_DO_BACKUP [--manter]" >&2; exit 1; }
MANTER=0; [ "${2:-}" = "--manter" ] && MANTER=1
BACKUP="$(cd "$BACKUP" && pwd)"
COLECAO="${QDRANT_COLECAO:-cacic_docs}"
PG_IMAGEM="${PG_IMAGEM:-postgres:15}"
QD_IMAGEM="${QDRANT_IMAGEM:-qdrant/qdrant:v1.19.2}"
PORTA="${QDRANT_PORTA_TESTE:-16333}"
DUMP="$BACKUP/postgres.dump"
SNAP="$BACKUP/qdrant_${COLECAO}.snapshot"
[ -s "$DUMP" ] && [ -s "$SNAP" ] || { echo "ERRO: faltam $DUMP ou $SNAP." >&2; exit 1; }
command -v curl >/dev/null || { echo "ERRO: curl é necessário no host." >&2; exit 1; }

PG="cacic_teste_pg_$$"
QD="cacic_teste_qdrant_$$"
limpar() {
  if [ "$MANTER" = 1 ]; then
    echo "Contêineres mantidos: $PG e $QD (docker rm -f -v $PG $QD)"
  else
    docker rm -f -v "$PG" "$QD" >/dev/null 2>&1 || true
  fi
}
trap limpar EXIT

echo "[1/4] Subindo $PG ($PG_IMAGEM) e $QD ($QD_IMAGEM, 127.0.0.1:$PORTA)"
docker run -d --name "$PG" -e POSTGRES_PASSWORD=teste -e POSTGRES_DB=cacic_db "$PG_IMAGEM" >/dev/null
docker run -d --name "$QD" -p "127.0.0.1:$PORTA:6333" "$QD_IMAGEM" >/dev/null

for _ in $(seq 1 60); do
  docker exec "$PG" pg_isready -U postgres -d cacic_db >/dev/null 2>&1 && break
  sleep 1
done
for _ in $(seq 1 60); do
  curl -fs "http://127.0.0.1:$PORTA/readyz" >/dev/null 2>&1 && break
  sleep 1
done
docker exec "$PG" pg_isready -U postgres -d cacic_db >/dev/null || { echo "ERRO: postgres de teste não subiu." >&2; exit 1; }
curl -fs "http://127.0.0.1:$PORTA/readyz" >/dev/null || { echo "ERRO: qdrant de teste não subiu." >&2; exit 1; }

echo "[2/4] Restaurando o dump no Postgres de teste"
docker exec -i "$PG" pg_restore -U postgres -d cacic_db --no-owner <"$DUMP"

echo "[3/4] Restaurando o snapshot no Qdrant de teste"
curl -fsS -X POST "http://127.0.0.1:$PORTA/collections/$COLECAO/snapshots/upload?priority=snapshot" \
  -F "snapshot=@$SNAP" >/dev/null

echo "[4/4] Conferindo"
echo "--- Postgres: linhas por tabela"
TABELAS="$(docker exec "$PG" psql -U postgres -d cacic_db -Atc "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY 1")"
[ -n "$TABELAS" ] || { echo "ERRO: nenhuma tabela restaurada." >&2; exit 1; }
for t in $TABELAS; do
  n="$(docker exec "$PG" psql -U postgres -d cacic_db -Atc "SELECT count(*) FROM \"$t\"")"
  echo "  $t: $n"
done
echo "--- Qdrant: pontos em $COLECAO"
PONTOS="$(curl -fsS "http://127.0.0.1:$PORTA/collections/$COLECAO" | python3 -c 'import json,sys; print(json.load(sys.stdin)["result"].get("points_count"))')"
echo "  points_count: $PONTOS"
case "$PONTOS" in '' | None | 0) echo "ERRO: coleção sem pontos." >&2; exit 1 ;; esac

echo "OK: backup restaurável. Compare as contagens com as da produção."
