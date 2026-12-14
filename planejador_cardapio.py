"""
planejador_cardapio.py
----------------------
Gera o planejamento de cardápio de uma semana (domingo -> sábado),
com 3 itens por dia, sem repetir item, e com Feijoada Litro fixa na quarta.

Gera também cardapio_semana.json (mesma informação em formato estruturado),
que o campanha_semana.py consome.

Uso:
    python planejador_cardapio.py --mes 2026-10
    python planejador_cardapio.py --mes 2026-10 --reset
    python planejador_cardapio.py --mes 2026-10 --data-inicio 2026-10-11
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlalchemy import text
from db import build_engine
from filtros_produto import eh_item_valido

# ---------------------------------------------------------------------
# Configuração
# ---------------------------------------------------------------------
BASE_DIR       = Path(__file__).resolve().parent
RELATORIOS_DIR = BASE_DIR / "relatorios"
RELATORIOS_DIR.mkdir(exist_ok=True)

ESTADO_SEMANA = RELATORIOS_DIR / "cardapio_semana.json"     # estado interno (histórico de usados)
SAIDA_TXT     = RELATORIOS_DIR / "cardapio_semana.txt"      # leitura humana
SAIDA_JSON    = RELATORIOS_DIR / "cardapio_estruturado.json"  # consumo por outros scripts

DIAS_ORDEM    = ["Domingo", "Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado"]
ITENS_POR_DIA = 3
INDICE_QUARTA = 3
FEIJOADA_FIXA = "FEIJOADA LITRO"


# ---------------------------------------------------------------------
# Consultas
# ---------------------------------------------------------------------

def top_produtos_do_mes(engine, mes_alvo: str, limite: int = 300) -> list[dict]:
    """Produtos mais vendidos no MESMO MÊS em anos anteriores."""
    try:
        _, mes_num = mes_alvo.split("-")
    except ValueError:
        raise SystemExit(f"[ERRO] --mes inválido: {mes_alvo}. Use YYYY-MM.")

    sql = text("""
        SELECT
            i.pdvProd_PRODUTODESCRICAO AS produto,
            SUM(i.pdvProd_QTD)         AS qtd,
            SUM(i.pdvProd_VALORTOTAL)  AS faturamento
        FROM pdv_produto i
        INNER JOIN pdvlcto_cad v
            ON v.pdvLcto_ID = i.pdvProd_NROLCTOID
        WHERE DATE_FORMAT(v.pdvLcto_DTEMISSAO, '%%Y-%%m') LIKE :sufixo
          AND v.pdvLcto_TIPO      = 'V'
          AND v.pdvLcto_STATUS    = 'C'
          AND v.pdvLcto_PREVENDA  = 'N'
          AND i.pdvProd_VALORTOTAL IS NOT NULL
          AND v.pdvLcto_DTEMISSAO >= DATE_SUB(CURDATE(), INTERVAL 3 YEAR)
        GROUP BY i.pdvProd_PRODUTODESCRICAO
        ORDER BY faturamento DESC
        LIMIT :lim
    """)
    with engine.connect() as conn:
        rows = conn.execute(sql, {"sufixo": f"%{mes_num}", "lim": limite}).all()
        return [dict(r._mapping) for r in rows]


def top_produtos_ultimos_90d(engine, limite: int = 300) -> list[dict]:
    sql = text("""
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
        LIMIT :lim
    """)
    with engine.connect() as conn:
        rows = conn.execute(sql, {"lim": limite}).all()
        return [dict(r._mapping) for r in rows]


def produto_por_dia_semana(engine, limite: int = 300) -> dict[str, list[dict]]:
    """
    Retorna { "Domingo": [{produto, faturamento}, ...], ... }
    Usa MySQL DAYOFWEEK: 1=Domingo ... 7=Sábado.
    """
    sql = text("""
        SELECT
            DAYOFWEEK(v.pdvLcto_DTEMISSAO) AS dow,
            i.pdvProd_PRODUTODESCRICAO     AS produto,
            SUM(i.pdvProd_VALORTOTAL)      AS faturamento
        FROM pdv_produto i
        INNER JOIN pdvlcto_cad v
            ON v.pdvLcto_ID = i.pdvProd_NROLCTOID
        WHERE v.pdvLcto_DTEMISSAO >= DATE_SUB(CURDATE(), INTERVAL 180 DAY)
          AND v.pdvLcto_TIPO      = 'V'
          AND v.pdvLcto_STATUS    = 'C'
          AND v.pdvLcto_PREVENDA  = 'N'
          AND i.pdvProd_VALORTOTAL IS NOT NULL
        GROUP BY dow, produto
        ORDER BY dow, faturamento DESC
    """)
    por_dow: dict[int, list[dict]] = {i: [] for i in range(1, 8)}
    with engine.connect() as conn:
        for r in conn.execute(sql).all():
            por_dow[r.dow].append({
                "produto": r.produto,
                "faturamento": float(r.faturamento or 0),
            })

    resultado: dict[str, list[dict]] = {}
    for idx, dia_nome in enumerate(DIAS_ORDEM):
        dow = idx + 1
        resultado[dia_nome] = por_dow[dow][:limite]
    return resultado


def horario_pico(engine) -> dict | None:
    """Retorna faixas horárias de maior volume. None se hora zerada."""
    with engine.connect() as conn:
        r = conn.execute(text("""
            SELECT
                MIN(TIME(pdvLcto_DTEMISSAO))  AS h_min,
                MAX(TIME(pdvLcto_DTEMISSAO))  AS h_max,
                COUNT(DISTINCT HOUR(pdvLcto_DTEMISSAO)) AS horas_distintas
            FROM pdvlcto_cad
            WHERE pdvLcto_TIPO     = 'V'
              AND pdvLcto_STATUS   = 'C'
              AND pdvLcto_PREVENDA = 'N'
        """)).first()

    if not r or (r.horas_distintas or 0) <= 2:
        return None

    with engine.connect() as conn:
        faixas = conn.execute(text("""
            SELECT
                HOUR(pdvLcto_DTEMISSAO) AS hora,
                COUNT(*)                AS vendas
            FROM pdvlcto_cad
            WHERE pdvLcto_TIPO     = 'V'
              AND pdvLcto_STATUS   = 'C'
              AND pdvLcto_PREVENDA = 'N'
            GROUP BY hora
            ORDER BY vendas DESC
        """)).all()

    return {
        "hora_min": str(r.h_min),
        "hora_max": str(r.h_max),
        "faixas": [(int(f.hora), int(f.vendas)) for f in faixas],
    }


# ---------------------------------------------------------------------
# Ranqueamento
# ---------------------------------------------------------------------

def montar_candidatos(engine, mes_alvo: str) -> tuple[list[dict], dict]:
    historico = top_produtos_do_mes(engine, mes_alvo, limite=300)
    atual     = top_produtos_ultimos_90d(engine, limite=300)
    por_dia   = produto_por_dia_semana(engine, limite=300)
    pico      = horario_pico(engine)

    mapa: dict[str, dict] = {}

    def add(nome_raw: str, valor: float, origem: str):
        nome = (nome_raw or "").strip()
        if not eh_item_valido(nome):
            return
        if nome not in mapa:
            mapa[nome] = {
                "produto": nome,
                "score":   0.0,
                "hist":    0.0,
                "atual":   0.0,
                "por_dia": {d: 0.0 for d in DIAS_ORDEM},
            }
        mapa[nome][origem] += valor
        mapa[nome]["score"] += valor

    for p in historico:
        add(p["produto"], float(p["faturamento"] or 0), "hist")
    for p in atual:
        add(p["produto"], float(p["faturamento"] or 0), "atual")

    for dia_nome, itens in por_dia.items():
        for it in itens:
            nome = (it["produto"] or "").strip()
            if nome in mapa:
                mapa[nome]["por_dia"][dia_nome] = it["faturamento"]

    lista = list(mapa.values())
    contexto = {"por_dia": por_dia, "pico": pico}
    return lista, contexto


def escolher_para_dia(candidatos: list[dict], dia: str, usados: set, n: int) -> list[dict]:
    def chave(c):
        afin = c["por_dia"].get(dia, 0.0)
        return 0.7 * afin + 0.3 * c["score"]

    disponiveis = [c for c in candidatos if c["produto"] not in usados]
    disponiveis.sort(key=chave, reverse=True)
    return disponiveis[:n]


# ---------------------------------------------------------------------
# Estado local (evita repetir entre semanas)
# ---------------------------------------------------------------------

def carregar_estado(mes_alvo: str, reset: bool) -> dict:
    if reset or not ESTADO_SEMANA.exists():
        estado = {"mes_alvo": mes_alvo, "usados": []}
        salvar_estado(estado)
        return estado
    try:
        with ESTADO_SEMANA.open("r", encoding="utf-8") as f:
            estado = json.load(f)
    except (json.JSONDecodeError, OSError):
        estado = {"mes_alvo": mes_alvo, "usados": []}
        salvar_estado(estado)
        return estado
    if not isinstance(estado, dict) or "usados" not in estado or estado.get("mes_alvo") != mes_alvo:
        estado = {"mes_alvo": mes_alvo, "usados": []}
        salvar_estado(estado)
    return estado


def salvar_estado(estado: dict) -> None:
    with ESTADO_SEMANA.open("w", encoding="utf-8") as f:
        json.dump(estado, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------
# Montagem da semana
# ---------------------------------------------------------------------

def proximo_domingo(base: date) -> date:
    if base.weekday() == 6:
        return base
    delta = (6 - base.weekday()) % 7
    return base + timedelta(days=delta)


def montar_semana(engine, mes_alvo: str, data_inicio: date) -> dict:
    estado = carregar_estado(mes_alvo, reset=False)
    usados = set(estado["usados"])

    candidatos, contexto = montar_candidatos(engine, mes_alvo)
    if not candidatos:
        raise SystemExit("[ERRO] Nenhum candidato válido após filtros.")

    plano_dias = []

    for offset, dia_nome in enumerate(DIAS_ORDEM):
        data_dia = data_inicio + timedelta(days=offset)

        if offset == INDICE_QUARTA:
            escolhidos = escolher_para_dia(candidatos, dia_nome, usados, 2)
            if len(escolhidos) < 2:
                raise SystemExit(f"[ERRO] Faltam candidatos para {dia_nome}.")
            itens_detalhe = [{
                "produto": FEIJOADA_FIXA,
                "score_dia": 0.0,
                "score_total": 0.0,
                "fixo": True,
            }]
            for e in escolhidos:
                itens_detalhe.append({
                    "produto": e["produto"],
                    "score_dia": round(e["por_dia"].get(dia_nome, 0.0), 2),
                    "score_total": round(e["score"], 2),
                    "fixo": False,
                })
                usados.add(e["produto"])
        else:
            escolhidos = escolher_para_dia(candidatos, dia_nome, usados, ITENS_POR_DIA)
            if len(escolhidos) < ITENS_POR_DIA:
                raise SystemExit(f"[ERRO] Faltam candidatos para {dia_nome}.")
            itens_detalhe = []
            for e in escolhidos:
                itens_detalhe.append({
                    "produto": e["produto"],
                    "score_dia": round(e["por_dia"].get(dia_nome, 0.0), 2),
                    "score_total": round(e["score"], 2),
                    "fixo": False,
                })
                usados.add(e["produto"])

        plano_dias.append({
            "dia_semana": dia_nome,
            "data": data_dia.isoformat(),
            "data_br": data_dia.strftime("%d/%m"),
            "itens": itens_detalhe,
        })

    estado["usados"] = list(usados)
    salvar_estado(estado)

    return {
        "mes_alvo": mes_alvo,
        "gerado_em": datetime.now().isoformat(timespec="seconds"),
        "data_inicio": data_inicio.isoformat(),
        "data_fim": (data_inicio + timedelta(days=6)).isoformat(),
        "dias": plano_dias,
        "contexto": contexto,
        "candidatos": candidatos,
    }


# ---------------------------------------------------------------------
# Saída — TXT (leitura humana)
# ---------------------------------------------------------------------

def escrever_txt(plano: dict) -> Path:
    pico = plano["contexto"]["pico"]

    with SAIDA_TXT.open("w", encoding="utf-8") as f:
        f.write("=" * 70 + "\n")
        f.write(f"CARDÁPIO DA SEMANA — {plano['mes_alvo']}\n")
        f.write(f"Gerado em: {plano['gerado_em']}\n")
        f.write(f"Início:    {plano['data_inicio']} (domingo)\n")
        f.write("=" * 70 + "\n\n")

        f.write("[CONTEXTO — HORÁRIO DE PICO]\n")
        if pico is None:
            f.write("  Hora da venda não preenchida no banco. Análise ignorada.\n")
        else:
            f.write(f"  Faixa detectada: {pico['hora_min']} até {pico['hora_max']}\n")
            f.write("  Top 5 horários (por volume):\n")
            for hora, vendas in pico["faixas"][:5]:
                f.write(f"    {hora:02d}h  ->  {vendas} vendas\n")
        f.write("\n")

        for d in plano["dias"]:
            f.write(f"{d['dia_semana']} dia {d['data_br']}\n")
            for it in d["itens"]:
                if it["fixo"]:
                    f.write(f"  - {it['produto']}    (fixo)\n")
                else:
                    f.write(
                        f"  - {it['produto']}"
                        f"    [afinidade do dia: R$ {it['score_dia']:,.2f}"
                        f" | score total: R$ {it['score_total']:,.2f}]\n"
                    )
            f.write("\n")

        f.write("-" * 70 + "\n")
        f.write("TOP 30 CANDIDATOS GERAIS (por score histórico + atual)\n")
        f.write("-" * 70 + "\n")
        ordenados = sorted(plano["candidatos"], key=lambda x: x["score"], reverse=True)
        for i, c in enumerate(ordenados[:30], 1):
            f.write(f"  {i:>2}. {c['produto']:<40}  R$ {c['score']:>12,.2f}\n")

    return SAIDA_TXT


# ---------------------------------------------------------------------
# Saída — JSON (consumo por outros scripts)
# ---------------------------------------------------------------------

def escrever_json(plano: dict) -> Path:
    """
    Gera cardapio_estruturado.json com apenas o necessário para
    o campanha_semana.py: dias e itens, mais período.
    """
    conteudo = {
        "mes_alvo":    plano["mes_alvo"],
        "data_inicio": plano["data_inicio"],
        "data_fim":    plano["data_fim"],
        "gerado_em":   plano["gerado_em"],
        "dias": [
            {
                "dia_semana": d["dia_semana"],
                "data":       d["data"],
                "data_br":    d["data_br"],
                "itens": [
                    {
                        "produto": it["produto"],
                        "fixo":    it["fixo"],
                    }
                    for it in d["itens"]
                ],
            }
            for d in plano["dias"]
        ],
    }
    SAIDA_JSON.write_text(
        json.dumps(conteudo, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return SAIDA_JSON


# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(description="Planejador de cardápio semanal.")
    parser.add_argument("--mes", required=True, help="Mês alvo YYYY-MM (ex: 2026-10)")
    parser.add_argument("--reset", action="store_true", help="Limpa histórico da semana")
    parser.add_argument("--data-inicio", help="Data do domingo YYYY-MM-DD.")
    args = parser.parse_args()

    if args.reset and ESTADO_SEMANA.exists():
        ESTADO_SEMANA.unlink()

    if args.data_inicio:
        data_inicio = datetime.strptime(args.data_inicio, "%Y-%m-%d").date()
        if data_inicio.weekday() != 6:
            raise SystemExit("[ERRO] --data-inicio precisa ser um domingo.")
    else:
        data_inicio = proximo_domingo(date.today())

    engine = build_engine()
    plano = montar_semana(engine, args.mes, data_inicio)

    caminho_txt  = escrever_txt(plano)
    caminho_json = escrever_json(plano)

    print(f"[OK] Cardápio (txt):   {caminho_txt}")
    print(f"[OK] Cardápio (json):  {caminho_json}")
    print(f"[OK] Semana:           {plano['data_inicio']} -> {plano['data_fim']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())