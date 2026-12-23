#!/usr/bin/env bash
# Sobe o backend LOCAL para avaliação com uma chave Gemini de um projeto Google separado.
#
# Por quê: a cota grátis do Gemini é por PROJETO do Google, não por chave. Avaliar com a chave
# da produção gasta a cota dela (3 rodadas de 34+20 itens, com reescrita, passam fácil de 100
# chamadas) e derruba o site para os alunos. Use uma chave de outro projeto só para avaliação.
#
# Uso:
#   export GOOGLE_API_KEY_AVALIACAO=...   # chave do projeto de avaliação (não é impressa)
#   ./eval/subir_backend_avaliacao.sh      # terminal 1 (fica em primeiro plano, porta 8000)
#   uv run python eval/avaliar.py --rodadas 3   # terminal 2, depois do backend carregar o bge-m3
# Os limites de uso (IP, dia, conversa, minuto) são relaxados só nesta execução.
set -euo pipefail

if [ -z "${GOOGLE_API_KEY_AVALIACAO:-}" ]; then
  echo "Erro: defina GOOGLE_API_KEY_AVALIACAO (chave Gemini de um projeto separado) no ambiente." >&2
  exit 1
fi

cd "$(dirname "$0")/../.."
export COMPOSE_HTTP_TIMEOUT=300

if docker compose version >/dev/null 2>&1; then
  COMPOSE=(docker compose)
else
  COMPOSE=(docker-compose)
fi

exec "${COMPOSE[@]}" run --rm --service-ports \
  -e GOOGLE_API_KEY="$GOOGLE_API_KEY_AVALIACAO" \
  -e LIMITE_MENSAGENS_POR_IP_POR_DIA=100000 \
  -e TETO_MENSAGENS_POR_DIA=100000 \
  -e LIMITE_MENSAGENS_POR_THREAD=1000 \
  -e LIMITE_MENSAGENS_POR_MINUTO=0 \
  -e PYTHONDONTWRITEBYTECODE=1 \
  backend
