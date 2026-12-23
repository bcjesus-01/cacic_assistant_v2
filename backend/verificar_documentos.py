"""Compara os documentos em data/ contra o manifesto de hash e relata diferenças.

Só leitura: não reindexa nada, não decide nada. Serve pra saber se algum PDF/MD mudou desde
a última vez que etl_pipeline.py ou adicionar_docs.py o processaram (ambos atualizam o
manifesto automaticamente ao indexar com sucesso).

Uso (a partir de backend/):
    uv run python verificar_documentos.py
"""

from pathlib import Path

from ingestao import comparar_notas, fonte_da_nota, listar_notas, substituido_por_nota
from versionamento import calcular_hash, carregar_manifesto, comparar

DIRETORIO_DADOS = "data"
RAIZ_REPO = Path(__file__).resolve().parent.parent
PASTA_NOTAS = RAIZ_REPO / "conhecimento"
MANIFESTO = "data/.manifesto_documentos.json"


def main() -> None:
    # chaves com '/' são notas de conhecimento/ (fonte relativa), fora do escopo de data/
    completo = carregar_manifesto(MANIFESTO)
    manifesto = {k: v for k, v in completo.items() if "/" not in k}
    resultado = comparar(DIRETORIO_DADOS, manifesto)
    # PDFs que as notas substituem não são indexados: não contam como novos/removidos
    for chave in ("novos", "mudaram", "sem_mudanca", "removidos"):
        resultado[chave] = [n for n in resultado[chave] if not substituido_por_nota(n)]
    try:
        atuais = {fonte_da_nota(n, RAIZ_REPO): calcular_hash(str(n)) for n in listar_notas(PASTA_NOTAS)}
    except FileNotFoundError:
        atuais = {}
        print(f"Aviso: pasta de notas não encontrada ({PASTA_NOTAS}).")
    notas = comparar_notas(completo, atuais)
    for rotulo, chave in (("Notas novas", "novos"), ("Notas que mudaram", "mudaram"), ("Notas removidas", "removidos")):
        if notas[chave]:
            print(f"{rotulo} — {len(notas[chave])}:")
            for nome in notas[chave]:
                print(f"  {nome}")

    if resultado["novos"]:
        print(f"Novos (nunca indexados) — {len(resultado['novos'])}:")
        for nome in resultado["novos"]:
            print(f"  {nome}")

    if resultado["mudaram"]:
        print(f"Mudaram desde a última indexação — {len(resultado['mudaram'])}:")
        for nome in resultado["mudaram"]:
            print(f"  {nome}")

    if resultado["removidos"]:
        print(f"No manifesto, mas o arquivo não existe mais em data/ — {len(resultado['removidos'])}:")
        for nome in resultado["removidos"]:
            print(f"  {nome}")

    if not any(resultado[c] for c in ("novos", "mudaram", "removidos")) and not any(notas.values()):
        print(f"Tudo em dia: {len(resultado['sem_mudanca'])} documento(s) sem mudança.")


if __name__ == "__main__":
    main()
