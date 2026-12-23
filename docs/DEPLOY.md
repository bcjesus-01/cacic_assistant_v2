# Deploy em produção (VM Hetzner Cloud)

Roteiro para subir o Assistente CACIC numa VM (testado para Hetzner Cloud, servidor CX23 —
x86_64, Ubuntu). Os Dockerfiles do projeto não têm nada específico de arquitetura, então o
mesmo roteiro vale pra qualquer VM Ubuntu/Debian x86_64 ou ARM64 de outro provedor, trocando
só o passo 2 (firewall).

Este roteiro assume que você já tem a VM criada e acesso SSH a ela. Tudo aqui é executado
**na VM**, não no seu notebook — exceto o passo 5 (`rsync`), que roda do notebook.

## 1. Instalar o Docker

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl gnupg
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo systemctl enable --now docker
sudo usermod -aG docker $USER
```

(Saia e entre de novo via SSH para o grupo `docker` valer, ou use `newgrp docker`.)

**Atenção**: o comando em produção é `docker compose` (plugin v2, sem hífen) — diferente do
`docker-compose` (v1) usado no seu notebook. Os arquivos YAML são compatíveis; só muda a forma
de chamar.

## 2. Abrir o firewall

Uma VM nova da Hetzner, por padrão, **não tem nenhum Firewall Cloud anexado** — todas as
portas ficam acessíveis de fora até você anexar um. O risco aqui é esquecer de restringir.

**a) No Hetzner Console**: crie um Firewall (*Firewall* → *Create Firewall*) com regras de
entrada (*Inbound*) permitindo TCP nas portas 22 (SSH), 80 e 443, origem `0.0.0.0/0` (e
`::/0` para IPv6) — depois anexe esse Firewall ao servidor (*Resources* → selecione a VM).
Sem isso, qualquer porta exposta no sistema fica acessível para qualquer IP.

**b) Na própria VM** (`ufw`, instalado mas inativo por padrão no Ubuntu):

```bash
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
```

## 3. Clonar o repositório

```bash
git clone https://github.com/bcjesus-01/cacic_assistant_v2.git
cd cacic_assistant_v2
```

## 4. Criar o `.env`

```bash
cp .env.example .env
nano .env   # preencher GOOGLE_API_KEY e POSTGRES_PASSWORD de verdade
```

Nunca comitar esse arquivo — ele só existe no seu notebook e na VM.

Variáveis opcionais de limites e de retenção de dados (`LIMITE_MENSAGENS_POR_MINUTO`,
`RETENCAO_*` etc.) estão na tabela do `README.md`; os padrões servem para começar.

## 5. Copiar o índice do Qdrant já pronto

O `qdrant_data/` não vem no `git clone` (é ignorado no repositório). O `git clone`/`git pull`
traz a pasta `conhecimento/` (notas da matriz e das disciplinas), mas **não** os PDFs
institucionais (`backend/data/` fica fora do git). Por isso o ETL completo
(`etl_pipeline.py`) não roda na VM: ele depende dos PDFs. O índice é montado no notebook e
**copiado** para a VM.

**Recomendado: `rsync` do `qdrant_data/` com o Qdrant parado nos dois lados.** Copiar os
arquivos de um Qdrant em funcionamento pode levar a um índice corrompido.

1. No notebook, com o índice já atualizado e conferido (ETL ou `adicionar_docs.py` rodados
   lá): `docker-compose stop qdrant` (Compose v1) ou `docker compose stop qdrant`.
2. Na VM: `cd ~/cacic_assistant_v2 && docker compose -f docker-compose.prod.yml stop qdrant`
   (no primeiro deploy ainda não há nada de pé, pule este passo).
3. Do notebook:

```bash
rsync -avz --delete --progress ./qdrant_data/ usuario@IP_DA_VM:~/cacic_assistant_v2/qdrant_data/
```

4. Suba o Qdrant de volta nos dois lados (no notebook, `docker-compose start qdrant`; na VM,
   o passo 6 abaixo) e confira a contagem de pontos, que deve ser igual nos dois:

```bash
docker compose -f docker-compose.prod.yml exec backend python -c \
  "import json,urllib.request; print(json.load(urllib.request.urlopen('http://qdrant:6333/collections/cacic_docs'))['result']['points_count'])"
```

**Alternativa (índice de produção antigo, só para acrescentar as notas):** na VM, depois do
`git pull` e com os serviços de pé, rode dentro do contêiner (o compose monta `./conhecimento`
em `/conhecimento`, somente leitura):

```bash
docker compose -f docker-compose.prod.yml exec backend python adicionar_docs.py /conhecimento
docker compose -f docker-compose.prod.yml exec backend python adicionar_docs.py --remover "data/Fluxograma de Ciência da Computação.pdf"
# e, para cada RESULTADO_*.pdf que ainda esteja no índice antigo:
docker compose -f docker-compose.prod.yml exec backend python adicionar_docs.py --remover "data/RESULTADO_<nome>.pdf"
```

Os `RESULTADO_*.pdf` e o Fluxograma são substituídos pelas notas; se ficarem no índice, a busca
traz o conteúdo duplicado. Essa alternativa exige acertar a lista de remoções à mão e deixa o
índice de produção diferente do que foi avaliado no notebook; por isso o `rsync` é o caminho
recomendado.

(`pgdata/`, o histórico de conversas de teste, não precisa ir — a VM começa com banco vazio,
que é o certo para produção.)

## 6. Subir os containers

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

A primeira subida demora: builda as duas imagens e baixa o bge-m3 (~2 GB) uma vez. O Qdrant
está fixado em `qdrant/qdrant:v1.19.2` e tem healthcheck; o backend só sobe depois que o
Postgres e o Qdrant estiverem saudáveis e tem healthcheck próprio (`start_period` de 180 s,
porque carrega o bge-m3). O Caddy espera apenas o backend e o frontend terem iniciado
(`service_started`), não ficarem saudáveis.

## 7. Verificar

```bash
docker compose -f docker-compose.prod.yml ps                     # tudo "Up"; backend, postgres e qdrant "healthy"
docker exec cacic_assistant_v2-backend-1 python -c \
  "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/health').read().decode())"
```

**Atenção**: `curl http://localhost/health` (via Caddy, porta 80) dá 404 — o Caddyfile só
roteia `/api/*` pro backend, `/health` nunca foi exposto publicamente. Pra testar de fora,
use a API de verdade:

```bash
curl -N -X POST https://assistentecacic.me/api/v1/chat/stream \
  -H "Content-Type: application/json" \
  -d '{"thread_id":"teste-deploy-01","message":"Quantas horas complementares preciso?"}'
```

De fora, acesse `https://assistentecacic.me/` no navegador pra ver a interface. Por
`http://IP_DA_VM/` o Caddy não serve o site: ele responde só ao domínio e redireciona HTTP
para HTTPS, então teste sempre pelo domínio.

## 8. RAM esperada

Medido no notebook (`docker stats`, stack completo em uso normal): backend ~720 MB, frontend
~140 MB, Postgres ~20 MB, Qdrant ~20 MB — pouco menos de 1 GB no total. O CX23 (4 GB) tem
folga real, mesmo contando o sistema operacional e picos de uso concorrente. Confira com
`free -h` na VM depois da subida, por garantia.

## Domínio e HTTPS

O domínio é `assistentecacic.me` (registro A `@` apontando para o IP público da VM). O
`Caddyfile` usa o nome do domínio no lugar de `:80`, e o Caddy provisiona e renova o certificado
Let's Encrypt sozinho (HTTP-01 na porta 80, por isso as portas 80 e 443 precisam estar abertas).
Para trocar de domínio: ajuste o registro DNS, troque o nome no `Caddyfile` e rode
`docker compose -f docker-compose.prod.yml restart caddy` **depois** do DNS propagar (se o Caddy
tentar antes, pode cair para o ambiente de teste da Let's Encrypt; reiniciá-lo depois resolve).

**Proxy na frente do Caddy:** o limite por IP usa o primeiro valor de `X-Forwarded-For`. Isso é
seguro hoje porque o Caddy é o único ponto de entrada e, sem `trusted_proxies`, descarta o
cabeçalho que o cliente mandar e escreve o IP real da conexão. Se um dia houver Cloudflare ou
outro proxy na frente do Caddy, configure `trusted_proxies` no Caddy (veja a documentação do
Caddy); sem isso, todos os alunos passam a ter o IP do proxy (um só limite para todos) ou o IP
fica forjável.

## Atualizar depois de um novo commit

```bash
git pull
docker compose -f docker-compose.prod.yml up -d --build
```

Se o commit mudou notas em `conhecimento/` ou documentos, o índice **não** se atualiza sozinho:
refaça o passo 5. Em desenvolvimento, mudar dependência do backend (`pyproject.toml`/`uv.lock`)
exige remover o volume `backend_venv` antes do rebuild (armadilha do volume nomeado do `.venv`);
em produção não há volume de `.venv`, o `--build` basta.

## Backup

Os scripts rodam no host, na pasta do projeto. Em produção, use o compose de produção:

```bash
COMPOSE_FILE=docker-compose.prod.yml scripts/backup.sh            # grava em ./backups/AAAA-MM-DD/
COMPOSE_FILE=docker-compose.prod.yml scripts/backup.sh /outra/pasta
scripts/restaurar_backup.sh backups/AAAA-MM-DD                    # teste de restauração
```

`backup.sh` grava `postgres.dump` (`pg_dump -Fc`) e `qdrant_cacic_docs.snapshot` (snapshot da
coleção). Variáveis: `BACKUP_DIR` (pasta base, padrão `./backups`) e `BACKUP_KEEP` (cópias
mantidas, padrão 7). Precisa dos serviços postgres, qdrant e backend de pé. Para rodar todo dia
às 03:00, no cron do host:

```text
0 3 * * * cd /caminho/cacic_assistant_v2 && COMPOSE_FILE=docker-compose.prod.yml scripts/backup.sh >> backups/cron.log 2>&1
```

`restaurar_backup.sh` restaura o backup em contêineres temporários (não toca em `pgdata/` nem em
`qdrant_data/`), confere as contagens e remove tudo; foi validado localmente em 2026-12-09
(1258 pontos no Qdrant e todas as tabelas do Postgres). Restaurar por cima da produção é manual
(passos no cabeçalho do script).

**Pendente:** o backup fica no mesmo servidor, então não protege contra perda da VM. O destino
remoto (rclone, rsync para outra máquina, disco externo) ainda não foi definido.

## Retenção de dados (LGPD)

`backend/limpar_dados.py` apaga dados pessoais vencidos (IP em `uso_diario`, feedback, perguntas
sem resposta e histórico de conversa). Prazos, em dias (`0` = não apagar aquela categoria), por
variável de ambiente no `.env`; os valores abaixo são os padrões, propostos e ainda sujeitos à
revisão formal de LGPD:

| Variável | Padrão |
| --- | --- |
| `RETENCAO_USO_DIARIO_DIAS` | 30 |
| `RETENCAO_FEEDBACK_DIAS` | 180 |
| `RETENCAO_SEM_RESPOSTA_DIAS` | 180 |
| `RETENCAO_HISTORICO_DIAS` | 90 |

```bash
docker compose -f docker-compose.prod.yml exec -T backend python limpar_dados.py --dry-run  # só conta
docker compose -f docker-compose.prod.yml exec -T backend python limpar_dados.py            # apaga
```

Tudo roda numa transação. Para agendar, cron do host (todo dia às 03:30; o docstring do script
traz o mesmo exemplo):

```text
30 3 * * * cd /caminho/cacic_assistant_v2 && docker compose -f docker-compose.prod.yml exec -T backend python limpar_dados.py >> /var/log/cacic_limpeza.log 2>&1
```
