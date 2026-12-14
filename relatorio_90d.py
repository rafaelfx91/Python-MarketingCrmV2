from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlalchemy import text
from sqlalchemy.engine import Engine

OUT_DIR = Path(__file__).parent / "relatorios"
OUT_DIR.mkdir(exist_ok=True)


def gerar(engine: Engine, fim: date, dias: int = 90) -> Path:
    ini = fim - timedelta(days=dias - 1)
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT data, qtd_vendas, qtd_itens, faturamento, ticket_medio "
                "FROM agg_vendas_dia WHERE data BETWEEN :ini AND :fim "
                "ORDER BY data"
            ),
            {"ini": ini, "fim": fim},
        ).mappings().all()

    total_v = sum(r["qtd_vendas"] for r in rows)
    total_f = sum(float(r["faturamento"]) for r in rows)

    out = OUT_DIR / f"relatorio_vendas_{dias}d.txt"
    with out.open("w", encoding="utf-8") as f:
        f.write("=" * 60 + "\n")
        f.write(f"RELATORIO DE VENDAS - ULTIMOS {dias} DIAS\n")
        f.write(f"Periodo: {ini.isoformat()} a {fim.isoformat()}\n")
        f.write("=" * 60 + "\n\n")
        for r in rows:
            f.write(f"{r['data'].isoformat()}\n")
            f.write(f"  Vendas.......: {r['qtd_vendas']}\n")
            f.write(f"  Itens........: {r['qtd_itens']}\n")
            f.write(f"  Faturamento..: R$ {float(r['faturamento']):,.2f}\n")
            f.write(f"  Ticket medio.: R$ {float(r['ticket_medio']):,.2f}\n\n")
        f.write("-" * 60 + "\n")
        f.write(f"TOTAL VENDAS.....: {total_v}\n")
        f.write(f"TOTAL FATURAMENTO: R$ {total_f:,.2f}\n")
    return out