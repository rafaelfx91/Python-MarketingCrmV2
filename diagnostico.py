"""
Diagnóstico rápido — faturamento mês a mês e top produtos.
Rode: python diagnostico.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlalchemy import text
from db import build_engine

engine = build_engine()

# ---------------------------------------------------------------------
# 1) Faturamento mês a mês (últimos 12 meses)
# ---------------------------------------------------------------------
print("\n" + "=" * 70)
print("FATURAMENTO MÊS A MÊS — últimos 12 meses")
print("=" * 70)

sql_meses = text("""
    SELECT
        DATE_FORMAT(pdvLcto_DTEMISSAO, '%Y-%m') AS mes,
        COUNT(*)                                AS vendas,
        SUM(pdvLcto_VALORTOTAL)                 AS faturamento
    FROM pdvlcto_cad
    WHERE pdvLcto_TIPO     = 'V'
      AND pdvLcto_STATUS   = 'C'
      AND pdvLcto_PREVENDA = 'N'
    GROUP BY mes
    ORDER BY mes DESC
    LIMIT 12
""")

with engine.connect() as conn:
    for r in conn.execute(sql_meses).all():
        print(f"  {r.mes}  |  vendas {r.vendas:>6}  |  R$ {float(r.faturamento or 0):>14,.2f}")


# ---------------------------------------------------------------------
# 2) Top 20 produtos — últimos 90 dias
# ---------------------------------------------------------------------
print("\n" + "=" * 70)
print("TOP 20 PRODUTOS — últimos 90 dias")
print("=" * 70)

sql_top = text("""
    SELECT
        i.pdvProd_PRODUTODESCRICAO AS produto,
        SUM(i.pdvProd_QTD)         AS qtd,
        SUM(i.pdvProd_VALORTOTAL)  AS faturamento
    FROM pdv_produto i
    INNER JOIN pdvlcto_cad v
        ON v.pdvLcto_ID = i.pdvProd_NROLCTOID
    WHERE v.pdvLcto_DTEMISSAO >= DATE_SUB(CURDATE(), INTERVAL 90 DAY)
      AND v.pdvLcto_TIPO      = 'V'
      AND v.pdvLcto_STATUS    = 'C'
      AND v.pdvLcto_PREVENDA  = 'N'
      AND i.pdvProd_VALORTOTAL IS NOT NULL
    GROUP BY i.pdvProd_PRODUTODESCRICAO
    ORDER BY faturamento DESC
    LIMIT 20
""")

with engine.connect() as conn:
    for i, r in enumerate(conn.execute(sql_top).all(), 1):
        nome = (r.produto or "(sem nome)")[:45]
        print(f"  {i:>2}. {nome:<45}  qtd {r.qtd or 0:>7}  |  R$ {float(r.faturamento or 0):>12,.2f}")


# ---------------------------------------------------------------------
# 3) Produtos que pararam de vender
#    (venderam nos últimos 365 dias, mas nada nos últimos 90)
# ---------------------------------------------------------------------
print("\n" + "=" * 70)
print("PRODUTOS PARADOS — venderam em 365d mas zero em 90d")
print("=" * 70)

sql_parados = text("""
    SELECT
        i.pdvProd_PRODUTODESCRICAO AS produto,
        SUM(i.pdvProd_QTD)         AS qtd_12m,
        MAX(v.pdvLcto_DTEMISSAO)   AS ultima_venda
    FROM pdv_produto i
    INNER JOIN pdvlcto_cad v
        ON v.pdvLcto_ID = i.pdvProd_NROLCTOID
    WHERE v.pdvLcto_DTEMISSAO >= DATE_SUB(CURDATE(), INTERVAL 365 DAY)
      AND v.pdvLcto_TIPO      = 'V'
      AND v.pdvLcto_STATUS    = 'C'
      AND v.pdvLcto_PREVENDA  = 'N'
    GROUP BY i.pdvProd_PRODUTODESCRICAO
    HAVING ultima_venda < DATE_SUB(CURDATE(), INTERVAL 90 DAY)
    ORDER BY qtd_12m DESC
    LIMIT 20
""")

with engine.connect() as conn:
    for i, r in enumerate(conn.execute(sql_parados).all(), 1):
        nome = (r.produto or "(sem nome)")[:45]
        print(f"  {i:>2}. {nome:<45}  qtd_12m {r.qtd_12m or 0:>6}  |  última: {r.ultima_venda}")

print("\n[OK] Diagnóstico concluído.\n")