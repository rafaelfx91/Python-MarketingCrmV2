from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import config
from sqlalchemy import text
from sqlalchemy.engine import Engine

PROCESSO = "agregacao_vendas"
JANELA_DIAS = 365


DDL = {
    "controle_execucao": """
        CREATE TABLE IF NOT EXISTS controle_execucao (
            processo VARCHAR(64) PRIMARY KEY,
            ultima_data_processada DATE NULL,
            atualizado_em DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                ON UPDATE CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "agg_vendas_dia": """
        CREATE TABLE IF NOT EXISTS agg_vendas_dia (
            data DATE PRIMARY KEY,
            qtd_vendas INT NOT NULL DEFAULT 0,
            qtd_itens INT NOT NULL DEFAULT 0,
            faturamento DECIMAL(12,2) NOT NULL DEFAULT 0,
            ticket_medio DECIMAL(12,2) NOT NULL DEFAULT 0,
            qtd_clientes_unicos INT NOT NULL DEFAULT 0
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "agg_vendas_mes": """
        CREATE TABLE IF NOT EXISTS agg_vendas_mes (
            ano_mes CHAR(7) PRIMARY KEY,
            qtd_vendas INT NOT NULL DEFAULT 0,
            qtd_itens INT NOT NULL DEFAULT 0,
            faturamento DECIMAL(12,2) NOT NULL DEFAULT 0,
            ticket_medio DECIMAL(12,2) NOT NULL DEFAULT 0,
            qtd_clientes_unicos INT NOT NULL DEFAULT 0
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "agg_produto_mes": """
        CREATE TABLE IF NOT EXISTS agg_produto_mes (
            ano_mes CHAR(7) NOT NULL,
            produto_id VARCHAR(64) NOT NULL,
            produto_nome VARCHAR(255) NULL,
            qtd INT NOT NULL DEFAULT 0,
            faturamento DECIMAL(12,2) NOT NULL DEFAULT 0,
            PRIMARY KEY (ano_mes, produto_id),
            INDEX idx_produto (produto_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    "agg_cliente_mes": """
        CREATE TABLE IF NOT EXISTS agg_cliente_mes (
            ano_mes CHAR(7) NOT NULL,
            cliente_id VARCHAR(64) NOT NULL,
            cliente_nome VARCHAR(255) NULL,
            qtd_compras INT NOT NULL DEFAULT 0,
            qtd_itens INT NOT NULL DEFAULT 0,
            faturamento DECIMAL(12,2) NOT NULL DEFAULT 0,
            PRIMARY KEY (ano_mes, cliente_id),
            INDEX idx_cliente (cliente_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
}


def criar_tabelas(engine: Engine) -> None:
    with engine.begin() as conn:
        for ddl in DDL.values():
            conn.execute(text(ddl))
        # garante linha de controle
        conn.execute(
            text(
                "INSERT INTO controle_execucao (processo) "
                "VALUES (:p) ON DUPLICATE KEY UPDATE processo = processo"
            ),
            {"p": PROCESSO},
        )


def get_ultima_data(engine: Engine) -> date | None:
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT ultima_data_processada FROM controle_execucao "
                "WHERE processo = :p"
            ),
            {"p": PROCESSO},
        ).first()
    return row[0] if row and row[0] else None


def set_ultima_data(engine: Engine, d: date) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE controle_execucao SET ultima_data_processada = :d "
                "WHERE processo = :p"
            ),
            {"d": d, "p": PROCESSO},
        )


def data_max_vendas(engine: Engine) -> date | None:
    sql = text(
        f"SELECT MAX(`{config.COL_VENDA_DATA}`) "
        f"FROM `{config.TABELA_VENDAS}`"
    )
    with engine.connect() as conn:
        return conn.execute(sql).scalar()


def janela(engine: Engine) -> tuple[date, date]:
    """Retorna (data_ini, data_fim) a processar."""
    fim = data_max_vendas(engine)
    if fim is None:
        raise RuntimeError("Nenhuma venda encontrada na tabela base.")
    inicio_janela = fim - timedelta(days=JANELA_DIAS - 1)
    ultima = get_ultima_data(engine)
    inicio = max(ultima, inicio_janela) if ultima else inicio_janela
    return inicio, fim


# ---------- Carga dos agregados ----------

def carregar_vendas_dia(engine: Engine, ini: date, fim: date) -> None:
    sql = text(f"""
        INSERT INTO agg_vendas_dia
            (data, qtd_vendas, qtd_itens, faturamento, ticket_medio, qtd_clientes_unicos)
        SELECT
            DATE(v.`{config.COL_VENDA_DATA}`) AS data,
            COUNT(DISTINCT v.`{config.COL_VENDA_ID}`) AS qtd_vendas,
            COALESCE(SUM(i.`{config.COL_ITEM_QTD}`), 0) AS qtd_itens,
            COALESCE(SUM(i.`{config.COL_ITEM_TOTAL}`), 0) AS faturamento,
            CASE WHEN COUNT(DISTINCT v.`{config.COL_VENDA_ID}`) = 0 THEN 0
                 ELSE ROUND(
                    COALESCE(SUM(i.`{config.COL_ITEM_TOTAL}`), 0)
                    / COUNT(DISTINCT v.`{config.COL_VENDA_ID}`), 2)
            END AS ticket_medio,
            COUNT(DISTINCT v.`{config.COL_VENDA_CLIENTE}`) AS qtd_clientes_unicos
        FROM `{config.TABELA_VENDAS}` v
        LEFT JOIN `{config.TABELA_ITENS}` i
            ON i.`{config.COL_ITEM_VENDA_ID}` = v.`{config.COL_VENDA_ID}`
        WHERE v.`{config.COL_VENDA_DATA}` BETWEEN :ini AND :fim
          AND v.`{config.COL_VENDA_TIPO}`     = 'V'
          AND v.`{config.COL_VENDA_STATUS}`   = 'C'
          AND v.`{config.COL_VENDA_PREVENDA}` = 'N'
        GROUP BY DATE(v.`{config.COL_VENDA_DATA}`)
        ON DUPLICATE KEY UPDATE
            qtd_vendas = VALUES(qtd_vendas),
            qtd_itens = VALUES(qtd_itens),
            faturamento = VALUES(faturamento),
            ticket_medio = VALUES(ticket_medio),
            qtd_clientes_unicos = VALUES(qtd_clientes_unicos)
    """)
    with engine.begin() as conn:
        conn.execute(sql, {"ini": ini, "fim": fim})


def carregar_vendas_mes(engine: Engine, ini: date, fim: date) -> None:
    sql = text(f"""
        INSERT INTO agg_vendas_mes
            (ano_mes, qtd_vendas, qtd_itens, faturamento, ticket_medio, qtd_clientes_unicos)
        SELECT
            DATE_FORMAT(v.`{config.COL_VENDA_DATA}`, '%%Y-%%m') AS ano_mes,
            COUNT(DISTINCT v.`{config.COL_VENDA_ID}`),
            COALESCE(SUM(i.`{config.COL_ITEM_QTD}`), 0),
            COALESCE(SUM(i.`{config.COL_ITEM_TOTAL}`), 0),
            CASE WHEN COUNT(DISTINCT v.`{config.COL_VENDA_ID}`) = 0 THEN 0
                 ELSE ROUND(
                    COALESCE(SUM(i.`{config.COL_ITEM_TOTAL}`), 0)
                    / COUNT(DISTINCT v.`{config.COL_VENDA_ID}`), 2)
            END,
            COUNT(DISTINCT v.`{config.COL_VENDA_CLIENTE}`)
        FROM `{config.TABELA_VENDAS}` v
        LEFT JOIN `{config.TABELA_ITENS}` i
            ON i.`{config.COL_ITEM_VENDA_ID}` = v.`{config.COL_VENDA_ID}`
        WHERE v.`{config.COL_VENDA_DATA}` BETWEEN :ini AND :fim
          AND v.`{config.COL_VENDA_TIPO}`     = 'V'
          AND v.`{config.COL_VENDA_STATUS}`   = 'C'
          AND v.`{config.COL_VENDA_PREVENDA}` = 'N'
        GROUP BY DATE_FORMAT(v.`{config.COL_VENDA_DATA}`, '%%Y-%%m')
        ON DUPLICATE KEY UPDATE
            qtd_vendas = VALUES(qtd_vendas),
            qtd_itens = VALUES(qtd_itens),
            faturamento = VALUES(faturamento),
            ticket_medio = VALUES(ticket_medio),
            qtd_clientes_unicos = VALUES(qtd_clientes_unicos)
    """)
    with engine.begin() as conn:
        conn.execute(sql, {"ini": ini, "fim": fim})


def carregar_produto_mes(engine: Engine, ini: date, fim: date) -> None:
    sql = text(f"""
        INSERT INTO agg_produto_mes
            (ano_mes, produto_id, produto_nome, qtd, faturamento)
        SELECT
            DATE_FORMAT(v.`{config.COL_VENDA_DATA}`, '%%Y-%%m') AS ano_mes,
            i.`{config.COL_ITEM_PRODUTO}` AS produto_id,
            MAX(i.`{config.COL_ITEM_PRODUTO_NOME}`) AS produto_nome,
            COALESCE(SUM(i.`{config.COL_ITEM_QTD}`), 0) AS qtd,
            COALESCE(SUM(i.`{config.COL_ITEM_TOTAL}`), 0) AS faturamento
        FROM `{config.TABELA_VENDAS}` v
        INNER JOIN `{config.TABELA_ITENS}` i
            ON i.`{config.COL_ITEM_VENDA_ID}` = v.`{config.COL_VENDA_ID}`
        WHERE v.`{config.COL_VENDA_DATA}` BETWEEN :ini AND :fim
          AND v.`{config.COL_VENDA_TIPO}`     = 'V'
          AND v.`{config.COL_VENDA_STATUS}`   = 'C'
          AND v.`{config.COL_VENDA_PREVENDA}` = 'N'
        GROUP BY ano_mes, produto_id
        ON DUPLICATE KEY UPDATE
            produto_nome = VALUES(produto_nome),
            qtd = VALUES(qtd),
            faturamento = VALUES(faturamento)
    """)
    with engine.begin() as conn:
        conn.execute(sql, {"ini": ini, "fim": fim})


def carregar_cliente_mes(engine: Engine, ini: date, fim: date) -> None:
    sql = text(f"""
        INSERT INTO agg_cliente_mes
            (ano_mes, cliente_id, cliente_nome, qtd_compras, qtd_itens, faturamento)
        SELECT
            DATE_FORMAT(v.`{config.COL_VENDA_DATA}`, '%%Y-%%m') AS ano_mes,
            v.`{config.COL_VENDA_CLIENTE}` AS cliente_id,
            COALESCE(
                MAX(c.`{config.COL_CLIENTE_NOME}`),
                MAX(v.`pdvLcto_NOMECLIENTE`),
                CONCAT('Cliente ', v.`{config.COL_VENDA_CLIENTE}`)
            ) AS cliente_nome,
            COUNT(DISTINCT v.`{config.COL_VENDA_ID}`) AS qtd_compras,
            COALESCE(SUM(i.`{config.COL_ITEM_QTD}`), 0) AS qtd_itens,
            COALESCE(SUM(i.`{config.COL_ITEM_TOTAL}`), 0) AS faturamento
        FROM `{config.TABELA_VENDAS}` v
        LEFT JOIN `{config.TABELA_ITENS}` i
            ON i.`{config.COL_ITEM_VENDA_ID}` = v.`{config.COL_VENDA_ID}`
        LEFT JOIN `{config.TABELA_CLIENTES}` c
            ON c.`{config.COL_CLIENTE_ID}` = v.`{config.COL_VENDA_CLIENTE}`
        WHERE v.`{config.COL_VENDA_DATA}` BETWEEN :ini AND :fim
          AND v.`{config.COL_VENDA_TIPO}`     = 'V'
          AND v.`{config.COL_VENDA_STATUS}`   = 'C'
          AND v.`{config.COL_VENDA_PREVENDA}` = 'N'
        GROUP BY ano_mes, cliente_id
        ON DUPLICATE KEY UPDATE
            cliente_nome = VALUES(cliente_nome),
            qtd_compras = VALUES(qtd_compras),
            qtd_itens = VALUES(qtd_itens),
            faturamento = VALUES(faturamento)
    """)
    with engine.begin() as conn:
        conn.execute(sql, {"ini": ini, "fim": fim})


def rodar_agregacao(engine: Engine) -> tuple[date, date]:
    criar_tabelas(engine)
    ini, fim = janela(engine)
    if ini > fim:
        return ini, fim

    carregar_vendas_dia(engine, ini, fim)
    carregar_vendas_mes(engine, ini, fim)
    carregar_produto_mes(engine, ini, fim)
    carregar_cliente_mes(engine, ini, fim)

    set_ultima_data(engine, fim)
    return ini, fim