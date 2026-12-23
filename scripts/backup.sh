#!/usr/bin/env bash
# Backup mínimo: pg_dump (formato custom) do Postgres + snapshot da coleção cacic_docs do Qdrant.
# NÃO decide destino remoto: grava numa pasta local; copiar para fora do servidor (rsync, rclone,
# disco externo) é decisão separada.
#
# Uso:   scripts/backup.sh [PASTA_BASE]          (padrão: ./backups ou $BACKUP_DIR)
# Grava: PASTA_BASE/AAAA-MM-DD/postgres.dump e PASTA_BASE/AAAA-MM-DD/qdrant_cacic_docs.snapshot
# Env:   BACKUP_DIR (pasta base), BACKUP_KEEP (cópias a manter, padrão 7), QDRANT_COLECAO
#        (padrão cacic_docs). Em produção: COMPOSE_FILE=docker-compose.prod.yml scripts/backup.sh
# Cron (host, 03:00):  0 3 * * * cd /caminho/cacic_assistant_v2 && COMPOSE_FILE=docker-compose.prod.yml scripts/backup.sh >> backups/cron.log 2>&1
# Pré-requisito: serviços postgres, qdrant e backend de pé (o acesso ao Qdrant roda dentro do
# backend, pois o Qdrant não publica porta).
set -euo pipefail

cd "$(dirname "$0")/.."
BASE="${1:-${BACKUP_DIR:-./backups}}"
KEEP="${BACKUP_KEEP:-7}"
COLECAO="${QDRANT_COLECAO:-cacic_docs}"
DATA="$(date +%F)"
DEST="$BASE/$DATA"

if docker compose version >/dev/null 2>&1; then
  DC=(docker compose)
elif command -v docker-compose >/dev/null 2>&1; then
  DC=(docker-compose)
else
  echo "ERRO: nem 'docker compose' nem 'docker-compose' encontrados." >&2
  exit 1
fi
case "$KEEP" in '' | *[!0-9]*) echo "ERRO: BACKUP_KEEP deve ser inteiro, recebido '$KEEP'." >&2; exit 1 ;; esac

mkdir -p "$DEST"
umask 077

echo "[1/3] Postgres: pg_dump -Fc cacic_db -> $DEST/postgres.dump"
"${DC[@]}" exec -T postgres pg_dump -U postgres -Fc cacic_db >"$DEST/postgres.dump.tmp"
mv "$DEST/postgres.dump.tmp" "$DEST/postgres.dump"

echo "[2/3] Qdrant: snapshot da coleção '$COLECAO' -> $DEST/qdrant_${COLECAO}.snapshot"
# Cria o snapshot, baixa o conteúdo para a saída padrão e apaga o snapshot do servidor.
"${DC[@]}" exec -T -e COLECAO="$COLECAO" backend python -c '
import json, os, shutil, sys, urllib.request as u
base = os.environ["QDRANT_URL"].rstrip("/"); col = os.environ["COLECAO"]
url = f"{base}/collections/{col}/snapshots"
nome = json.load(u.urlopen(u.Request(url, method="POST"), timeout=600))["result"]["name"]
try:
    with u.urlopen(f"{url}/{nome}", timeout=600) as r:
        shutil.copyfileobj(r, sys.stdout.buffer)
finally:
    u.urlopen(u.Request(f"{url}/{nome}", method="DELETE"), timeout=60).read()
' >"$DEST/qdrant_${COLECAO}.snapshot.tmp"
mv "$DEST/qdrant_${COLECAO}.snapshot.tmp" "$DEST/qdrant_${COLECAO}.snapshot"

for f in postgres.dump "qdrant_${COLECAO}.snapshot"; do
  [ -s "$DEST/$f" ] || { echo "ERRO: $DEST/$f está vazio." >&2; exit 1; }
done

echo "[3/3] Retenção local: mantendo as $KEEP cópias mais recentes em $BASE"
# Só considera pastas com nome AAAA-MM-DD diretamente dentro de BASE.
mapfile -t ANTIGAS < <(find "$BASE" -mindepth 1 -maxdepth 1 -type d -name '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' | sort -r | tail -n +"$((KEEP + 1))")
for d in "${ANTIGAS[@]}"; do
  echo "  removendo cópia antiga $d"
  rm -r -- "$d"
done

echo "OK: backup em $DEST ($(du -sh "$DEST" | cut -f1))."
