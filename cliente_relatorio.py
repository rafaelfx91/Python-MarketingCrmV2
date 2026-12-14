"""
cliente_relatorio.py
--------------------
Gera um txt por cliente com resumo de compras, favoritos e histórico.

Estrutura:
  relatorios/clientes/
    ativos/
      {id}_{nome}.txt
      _indice_ativos.txt
    inativos/
      {id}_{nome}.txt
      _indice_inativos.txt
    snapshots/
      AAAA-MM-DD/
        ativos/
        inativos/

Regras:
  - Somente venda real (TIPO='V', STATUS='C', PREVENDA='N')
  - Ativo   = última compra <= 60 dias
  - Inativo = última compra >  60 dias
  - Fidelidade por intervalo médio entre compras:
      Fiel       <= 7 dias
      Semi-fiel  8 a 15 dias
      Não-fiel   > 15 dias
  - FAVORITOS: só refeições (exclui doce, bebida, tamanho, taxa)
  - HISTÓRICO: mostra tudo, exceto tamanho/embalagem/taxa
  - Arquivo do cliente só é reescrito se o conteúdo mudou.

Uso:
    python cliente_relatorio.py
    python cliente_relatorio.py --forcar       (reescreve tudo)
    python cliente_relatorio.py --snapshot     (força snapshot do dia)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlalchemy import text
from db import build_engine
from filtros_produto import eh_item_valido, eh_refeicao

# ---------------------------------------------------------------------
# Configuração
# ---------------------------------------------------------------------
BASE_DIR       = Path(__file__).resolve().parent
RELATORIOS_DIR = BASE_DIR / "relatorios" / "clientes"
ATIVOS_DIR     = RELATORIOS_DIR / "ativos"
INATIVOS_DIR   = RELATORIOS_DIR / "inativos"
SNAP_DIR       = RELATORIOS_DIR / "snapshots"
HASHES_FILE    = RELATORIOS_DIR / "_hashes.json"

for d in (RELATORIOS_DIR, ATIVOS_DIR, INATIVOS_DIR, SNAP_DIR):
    d.mkdir(parents=True, exist_ok=True)

DIAS_ATIVO    = 60
JANELA_DIAS   = 365
DIAS_FIEL     = 7
DIAS_SEMIFIEL = 15


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------

def sanitizar(nome: str) -> str:
    """Remove acento, espaço e deixa em minúsculo — pronto para nome de arquivo."""
    if not nome:
        return "sem_nome"
    n = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode("ascii")
    n = re.sub(r"[^a-zA-Z0-9]+", "_", n).strip("_").lower()
    return n or "sem_nome"


def telefone_cliente(row) -> str:
    """Prioridade: WhatsApp > FONE1 > FONE2 > CONTATO > RESIDENCIAL."""
    for campo in ("cli_WHATSAPP", "cli_FONE1", "cli_FONE2",
                  "cli_FONECONTATO", "cli_FONERESIDENCIAL"):
        v = row.get(campo)
        if v:
            s = str(v).strip()
            if s and s != "0":
                return s
    return "(sem telefone)"


def fidelidade(intervalo_medio: float) -> str:
    if intervalo_medio <= DIAS_FIEL:
        return "Fiel"
    if intervalo_medio <= DIAS_SEMIFIEL:
        return "Semi-fiel"
    return "Não-fiel"


def carregar_hashes() -> dict:
    if HASHES_FILE.exists():
        try:
            return json.loads(HASHES_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def salvar_hashes(h: dict) -> None:
    HASHES_FILE.write_text(json.dumps(h, ensure_ascii=False, indent=2), encoding="utf-8")


def md5(s: str) -> str:
    return hashlib.md5(s.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------
# Queries
# ---------------------------------------------------------------------

def buscar_clientes_com_venda(engine, ini: date) -> list[dict]:
    """
    Clientes que compraram pelo menos 1x no período (venda real),
    com dados cadastrais para telefone.
    """
    sql = text("""
        SELECT
            c.cli_ID                  AS cliente_id,
            c.cli_NOMERAZAO           AS nome,
            c.cli_WHATSAPP            AS cli_WHATSAPP,
            c.cli_FONE1               AS cli_FONE1,
            c.cli_FONE2               AS cli_FONE2,
            c.cli_FONECONTATO         AS cli_FONECONTATO,
            c.cli_FONERESIDENCIAL     AS cli_FONERESIDENCIAL,
            COUNT(DISTINCT v.pdvLcto_ID) AS qtd_compras,
            SUM(i.pdvProd_VALORTOTAL)    AS total_gasto,
            MIN(v.pdvLcto_DTEMISSAO)     AS primeira_compra,
            MAX(v.pdvLcto_DTEMISSAO)     AS ultima_compra
        FROM cliente_cad c
        INNER JOIN pdvlcto_cad v
            ON v.pdvLcto_CLIENTE = c.cli_ID
        INNER JOIN pdv_produto i
            ON i.pdvProd_NROLCTOID = v.pdvLcto_ID
        WHERE v.pdvLcto_DTEMISSAO >= :ini
          AND v.pdvLcto_TIPO      = 'V'
          AND v.pdvLcto_STATUS    = 'C'
          AND v.pdvLcto_PREVENDA  = 'N'
          AND i.pdvProd_VALORTOTAL IS NOT NULL
        GROUP BY c.cli_ID, c.cli_NOMERAZAO,
                 c.cli_WHATSAPP, c.cli_FONE1, c.cli_FONE2,
                 c.cli_FONECONTATO, c.cli_FONERESIDENCIAL
    """)
    with engine.connect() as conn:
        rows = conn.execute(sql, {"ini": ini}).all()
        return [dict(r._mapping) for r in rows]


def buscar_itens_por_cliente(engine, ini: date, ids: list[int]) -> list[dict]:
    """
    Itens vendidos para os clientes-alvo no período.
    ids precisa ser lista de inteiros (validados antes).
    """
    if not ids:
        return []
    ids = [int(x) for x in ids]
    placeholders = ",".join(str(x) for x in ids)

    sql = text(f"""
        SELECT
            v.pdvLcto_CLIENTE          AS cliente_id,
            v.pdvLcto_ID               AS venda_id,
            v.pdvLcto_DTEMISSAO        AS data_venda,
            i.pdvProd_PRODUTODESCRICAO AS produto,
            i.pdvProd_QTD              AS qtd,
            i.pdvProd_VALORTOTAL       AS valor
        FROM pdvlcto_cad v
        INNER JOIN pdv_produto i
            ON i.pdvProd_NROLCTOID = v.pdvLcto_ID
        WHERE v.pdvLcto_DTEMISSAO >= :ini
          AND v.pdvLcto_TIPO      = 'V'
          AND v.pdvLcto_STATUS    = 'C'
          AND v.pdvLcto_PREVENDA  = 'N'
          AND i.pdvProd_VALORTOTAL IS NOT NULL
          AND v.pdvLcto_CLIENTE IN ({placeholders})
        ORDER BY v.pdvLcto_CLIENTE, v.pdvLcto_DTEMISSAO DESC
    """)
    with engine.connect() as conn:
        rows = conn.execute(sql, {"ini": ini}).all()
        return [dict(r._mapping) for r in rows]


# ---------------------------------------------------------------------
# Análise por cliente
# ---------------------------------------------------------------------

def analisar_cliente(cliente: dict, itens: list[dict], hoje: date) -> dict:
    """
    Recebe cabeçalho + itens do cliente.
    - FAVORITOS  -> só refeições (eh_refeicao)
    - HISTÓRICO  -> tudo, exceto tamanho/embalagem/taxa
    """
    # --- Favoritos (só refeição) ---
    por_produto: dict[str, dict] = {}
    for it in itens:
        prod = (it["produto"] or "").strip()
        if not prod or not eh_refeicao(prod):
            continue
        if prod not in por_produto:
            por_produto[prod] = {
                "produto": prod,
                "qtd": 0.0,
                "vendas_distintas": set(),
                "valor": 0.0,
                "ultima_data": None,
            }
        d = por_produto[prod]
        d["qtd"] += float(it["qtd"] or 0)
        d["vendas_distintas"].add(it["venda_id"])
        d["valor"] += float(it["valor"] or 0)
        if d["ultima_data"] is None or it["data_venda"] > d["ultima_data"]:
            d["ultima_data"] = it["data_venda"]

    lista = list(por_produto.values())

    mais_comprado  = max(lista, key=lambda x: x["qtd"], default=None)
    mais_frequente = max(lista, key=lambda x: len(x["vendas_distintas"]), default=None)
    maior_valor    = max(lista, key=lambda x: x["valor"], default=None)
    mais_recente   = max(lista, key=lambda x: x["ultima_data"] or datetime.min, default=None)

    # --- Recência / fidelidade ---
    ultima = cliente["ultima_compra"]
    if isinstance(ultima, str):
        ultima = datetime.fromisoformat(ultima)
    dias_sem_comprar = (hoje - ultima.date()).days if ultima else None

    qtd = cliente["qtd_compras"] or 0
    primeira = cliente["primeira_compra"]
    if isinstance(primeira, str):
        primeira = datetime.fromisoformat(primeira)
    intervalo_medio = None
    if qtd and qtd > 1 and primeira and ultima:
        intervalo_medio = (ultima - primeira).days / (qtd - 1)
    fid = fidelidade(intervalo_medio) if intervalo_medio is not None else "Não-fiel"

    # --- Histórico (tudo, menos tamanho/embalagem/taxa) ---
    historico = sorted(
        [it for it in itens if eh_item_valido((it["produto"] or "").strip())],
        key=lambda x: x["data_venda"],
        reverse=True,
    )

    return {
        "cliente_id": cliente["cliente_id"],
        "nome": cliente["nome"],
        "telefone": telefone_cliente(cliente),
        "qtd_compras": qtd,
        "total_gasto": float(cliente["total_gasto"] or 0),
        "primeira_compra": primeira,
        "ultima_compra": ultima,
        "dias_sem_comprar": dias_sem_comprar,
        "intervalo_medio": intervalo_medio,
        "fidelidade": fid,
        "favoritos": {
            "mais_comprado": mais_comprado,
            "mais_frequente": mais_frequente,
            "maior_valor": maior_valor,
            "mais_recente": mais_recente,
        },
        "historico": historico,
    }


# ---------------------------------------------------------------------
# Render
# ---------------------------------------------------------------------

def render_txt(c: dict) -> str:
    linhas = []
    linhas.append("=" * 70)
    linhas.append(f"{c['nome']}  (ID {c['cliente_id']})")
    linhas.append(f"Telefone: {c['telefone']}")
    linhas.append("=" * 70)
    linhas.append("")
    linhas.append(
        f"Última compra: {c['ultima_compra'].strftime('%Y-%m-%d') if c['ultima_compra'] else '-'}"
        f"  ({c['dias_sem_comprar']} dias atrás)"
    )
    linhas.append(f"Total no período: R$ {c['total_gasto']:,.2f} em {c['qtd_compras']} compras")

    if c["intervalo_medio"] is not None:
        linhas.append(
            f"Intervalo médio entre compras: {c['intervalo_medio']:.1f} dias"
            f"  ->  {c['fidelidade']}"
        )
    else:
        linhas.append(f"Fidelidade: {c['fidelidade']}")
    linhas.append("")

    f = c["favoritos"]
    linhas.append("FAVORITOS (só refeição)")
    if f["mais_comprado"]:
        p = f["mais_comprado"]
        linhas.append(f"  1. Mais comprado  : {p['produto']}  ({p['qtd']:.0f} un)")
    if f["mais_frequente"]:
        p = f["mais_frequente"]
        linhas.append(f"  2. Mais frequente : {p['produto']}  ({len(p['vendas_distintas'])} compras)")
    if f["maior_valor"]:
        p = f["maior_valor"]
        linhas.append(f"  3. Maior valor    : {p['produto']}  (R$ {p['valor']:,.2f})")
    if f["mais_recente"]:
        p = f["mais_recente"]
        data_s = p["ultima_data"].strftime("%Y-%m-%d") if p["ultima_data"] else "-"
        linhas.append(f"  4. Mais recente   : {p['produto']}  ({data_s})")
    linhas.append("")

    linhas.append("HISTÓRICO COMPLETO (últimos 12 meses)")
    linhas.append("-" * 70)
    for h in c["historico"]:
        data_s = h["data_venda"].strftime("%Y-%m-%d") if h["data_venda"] else "-"
        linhas.append(
            f"  {data_s}  {h['produto']:<40}  x{float(h['qtd'] or 0):>6.2f}"
            f"  R$ {float(h['valor'] or 0):>10,.2f}"
        )

    return "\n".join(linhas) + "\n"


# ---------------------------------------------------------------------
# Escrita em disco
# ---------------------------------------------------------------------

def escrever_cliente(c: dict, hashes: dict, forcar: bool) -> bool:
    """Escreve o txt se o conteúdo mudou (ou se --forcar). Retorna True se escreveu."""
    txt = render_txt(c)

    pasta = ATIVOS_DIR if (c["dias_sem_comprar"] is not None and c["dias_sem_comprar"] <= DIAS_ATIVO) else INATIVOS_DIR
    nome_arq = f"{c['cliente_id']}_{sanitizar(c['nome'])}.txt"
    caminho = pasta / nome_arq

    chave = str(caminho)
    novo_hash = md5(txt)
    if not forcar and hashes.get(chave) == novo_hash and caminho.exists():
        return False

    caminho.write_text(txt, encoding="utf-8")
    hashes[chave] = novo_hash
    return True


def escrever_indice(clientes_render: list[dict], pasta: Path, nome: str) -> None:
    linhas = []
    linhas.append(
        f"{'ID':<8} | {'Nome':<30} | {'Telefone':<15} | "
        f"{'Última':<12} | {'Dias':>4} | {'R$ total':>12} | Fidelidade"
    )
    linhas.append("-" * 110)
    for c in sorted(clientes_render, key=lambda x: x["total_gasto"], reverse=True):
        ult = c["ultima_compra"].strftime("%Y-%m-%d") if c["ultima_compra"] else "-"
        tel = (c["telefone"] or "")[:15]
        linhas.append(
            f"{c['cliente_id']:<8} | {c['nome'][:30]:<30} | {tel:<15} | "
            f"{ult:<12} | {c['dias_sem_comprar']:>4} | "
            f"{c['total_gasto']:>12,.2f} | {c['fidelidade']}"
        )
    (pasta / nome).write_text("\n".join(linhas) + "\n", encoding="utf-8")


def fazer_snapshot() -> Path:
    hoje = date.today().isoformat()
    destino = SNAP_DIR / hoje
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True)
    for origem in (ATIVOS_DIR, INATIVOS_DIR):
        shutil.copytree(origem, destino / origem.name)
    return destino


# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(description="Relatório de clientes.")
    parser.add_argument("--forcar", action="store_true", help="Reescreve todos os txt")
    parser.add_argument("--snapshot", action="store_true", help="Força snapshot do dia")
    args = parser.parse_args()

    hoje = date.today()
    ini = hoje - timedelta(days=JANELA_DIAS)

    print(f"[1/5] Buscando clientes com venda real desde {ini}...")
    engine = build_engine()
    clientes = buscar_clientes_com_venda(engine, ini)
    print(f"      {len(clientes)} clientes encontrados")

    if not clientes:
        print("[AVISO] Nenhum cliente com venda no período. Encerrando.")
        return 0

    ids = [c["cliente_id"] for c in clientes]
    print(f"[2/5] Buscando itens desses {len(ids)} clientes...")
    itens = buscar_itens_por_cliente(engine, ini, ids)
    print(f"      {len(itens)} itens")

    itens_por_cli: dict[int, list[dict]] = {}
    for it in itens:
        itens_por_cli.setdefault(it["cliente_id"], []).append(it)

    print("[3/5] Analisando cada cliente...")
    render: list[dict] = []
    for c in clientes:
        cid = c["cliente_id"]
        dados = analisar_cliente(c, itens_por_cli.get(cid, []), hoje)
        render.append(dados)

    print("[4/5] Escrevendo arquivos por cliente...")
    hashes = carregar_hashes()
    escritos = 0
    for r in render:
        if escrever_cliente(r, hashes, args.forcar):
            escritos += 1
    salvar_hashes(hashes)
    print(f"      {escritos} arquivos escritos (resto sem mudança)")

    ativos   = [r for r in render if r["dias_sem_comprar"] is not None and r["dias_sem_comprar"] <= DIAS_ATIVO]
    inativos = [r for r in render if r["dias_sem_comprar"] is None or r["dias_sem_comprar"] > DIAS_ATIVO]

    escrever_indice(ativos,   ATIVOS_DIR,   "_indice_ativos.txt")
    escrever_indice(inativos, INATIVOS_DIR, "_indice_inativos.txt")
    print(f"      Índice: {len(ativos)} ativos | {len(inativos)} inativos")

    print("[5/5] Snapshot...")
    if args.snapshot or date.today().weekday() == 0:  # segunda
        d = fazer_snapshot()
        print(f"      Snapshot em {d}")
    else:
        print("      Snapshot não é hoje (segunda). Use --snapshot para forçar.")

    print("\n[OK] Concluído.")
    print(f"     Ativos:   {ATIVOS_DIR}")
    print(f"     Inativos: {INATIVOS_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())