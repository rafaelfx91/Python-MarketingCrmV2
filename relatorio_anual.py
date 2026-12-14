from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlalchemy import text
from sqlalchemy.engine import Engine

OUT_DIR = Path(__file__).parent / "relatorios"
OUT_DIR.mkdir(exist_ok=True)


def gerar(engine: Engine) -> Path:
    with engine.connect() as conn:
        meses = conn.execute(
            text(
                "SELECT ano_mes, qtd_vendas, qtd_itens, faturamento, "
                "ticket_medio, qtd_clientes_unicos "
                "FROM agg_vendas_mes ORDER BY ano_mes"
            )
        ).mappings().all()

        top_prod = conn.execute(
            text(
                "SELECT produto_id, MAX(produto_nome) AS nome, "
                "SUM(qtd) AS qtd, SUM(faturamento) AS fat "
                "FROM agg_produto_mes GROUP BY produto_id "
                "ORDER BY fat DESC LIMIT 20"
            )
        ).mappings().all()

    out = OUT_DIR / "relatorio_estrategico_anual.txt"
    with out.open("w", encoding="utf-8") as f:
        f.write("=" * 60 + "\n")
        f.write("RELATORIO ESTRATEGICO - 12 MESES\n")
        f.write("=" * 60 + "\n\n")

        f.write("[EVOLUCAO MENSAL]\n")
        for m in meses:
            f.write(
                f"  {m['ano_mes']} | vendas {m['qtd_vendas']:>5} | "
                f"fatur. R$ {float(m['faturamento']):>12,.2f} | "
                f"ticket R$ {float(m['ticket_medio']):>8,.2f} | "
                f"clientes {m['qtd_clientes_unicos']}\n"
            )

        f.write("\n[TOP 20 PRODUTOS - 12 MESES]\n")
        for i, p in enumerate(top_prod, 1):
            nome = p["nome"] or "(sem nome)"
            f.write(
                f"  {i:>2}. ({p['produto_id']}) {nome[:40]:<40} "
                f"qtd {p['qtd']:>6} | R$ {float(p['fat']):>12,.2f}\n"
            )
    return out