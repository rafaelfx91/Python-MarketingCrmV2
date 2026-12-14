from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlalchemy import text
from sqlalchemy.engine import Engine

OUT_DIR = Path(__file__).parent / "relatorios"
OUT_DIR.mkdir(exist_ok=True)


def gerar(engine: Engine) -> Path:
    with engine.connect() as conn:
        melhor = conn.execute(
            text(
                "SELECT ano_mes, faturamento FROM agg_vendas_mes "
                "ORDER BY faturamento DESC LIMIT 1"
            )
        ).first()
        pior = conn.execute(
            text(
                "SELECT ano_mes, faturamento FROM agg_vendas_mes "
                "ORDER BY faturamento ASC LIMIT 1"
            )
        ).first()
        total = conn.execute(
            text("SELECT SUM(faturamento), SUM(qtd_vendas) FROM agg_vendas_mes")
        ).first()
        produto_top = conn.execute(
            text(
                "SELECT produto_id, MAX(produto_nome) AS nome, SUM(qtd) AS q "
                "FROM agg_produto_mes GROUP BY produto_id "
                "ORDER BY q DESC LIMIT 1"
            )
        ).first()

    out = OUT_DIR / "overview_agente.txt"
    with out.open("w", encoding="utf-8") as f:
        f.write("OVERVIEW DO AGENTE - MEMORIA DE NEGOCIO\n")
        f.write(f"Gerado em: {date.today().isoformat()}\n")
        f.write("-" * 50 + "\n")
        if total and total[0]:
            f.write(f"Faturamento total 12m..: R$ {float(total[0]):,.2f}\n")
            f.write(f"Vendas totais 12m......: {total[1]}\n")
        if melhor:
            f.write(
                f"Melhor mes.............: {melhor[0]} "
                f"(R$ {float(melhor[1]):,.2f})\n"
            )
        if pior:
            f.write(
                f"Pior mes...............: {pior[0]} "
                f"(R$ {float(pior[1]):,.2f})\n"
            )
        if produto_top:
            f.write(
                f"Produto mais vendido...: ({produto_top[0]}) "
                f"{produto_top[1]} - {produto_top[2]} un\n"
            )
    return out