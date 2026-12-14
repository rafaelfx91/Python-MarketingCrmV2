"""
Introspecção completa do schema MySQL -> aprendizagemBanco.txt
Uso: python db_introspect.py
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

# Garante que o diretório do próprio script esteja no sys.path
# (evita ModuleNotFoundError: No module named 'config')
sys.path.insert(0, str(Path(__file__).resolve().parent))

import config
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

OUTPUT_FILE = Path(__file__).parent / "aprendizagemBanco.txt"


def build_engine():
    url = (
        f"mysql+pymysql://{config.user}:{quote_plus(config.password)}"
        f"@{config.host}:{config.port}/{config.database}?charset=utf8mb4"
    )
    return create_engine(url, pool_pre_ping=True, future=True)


def fetch_all(conn, sql: str, **params):
    return conn.execute(text(sql), params).mappings().all()


def get_tables(conn) -> list[str]:
    rows = fetch_all(
        conn,
        """
        SELECT TABLE_NAME
        FROM information_schema.TABLES
        WHERE TABLE_SCHEMA = :db AND TABLE_TYPE = 'BASE TABLE'
        ORDER BY TABLE_NAME
        """,
        db=config.database,
    )
    return [r["TABLE_NAME"] for r in rows]


def get_table_info(conn, table: str) -> dict:
    cols = fetch_all(
        conn,
        """
        SELECT COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_KEY,
               COLUMN_DEFAULT, EXTRA, COLUMN_COMMENT
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = :db AND TABLE_NAME = :tb
        ORDER BY ORDINAL_POSITION
        """,
        db=config.database, tb=table,
    )
    idx = fetch_all(
        conn,
        """
        SELECT INDEX_NAME, NON_UNIQUE,
               GROUP_CONCAT(COLUMN_NAME ORDER BY SEQ_IN_INDEX) AS cols
        FROM information_schema.STATISTICS
        WHERE TABLE_SCHEMA = :db AND TABLE_NAME = :tb
        GROUP BY INDEX_NAME, NON_UNIQUE
        """,
        db=config.database, tb=table,
    )
    fks = fetch_all(
        conn,
        """
        SELECT CONSTRAINT_NAME, COLUMN_NAME,
               REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME
        FROM information_schema.KEY_COLUMN_USAGE
        WHERE TABLE_SCHEMA = :db AND TABLE_NAME = :tb
          AND REFERENCED_TABLE_NAME IS NOT NULL
        """,
        db=config.database, tb=table,
    )
    ddl = fetch_all(conn, f"SHOW CREATE TABLE `{table}`")
    create_stmt = ddl[0]["Create Table"] if ddl else ""

    # contagem real de linhas
    try:
        total = conn.execute(text(f"SELECT COUNT(*) AS c FROM `{table}`")).scalar()
    except SQLAlchemyError:
        total = None

    return {
        "columns": cols,
        "indexes": idx,
        "fks": fks,
        "ddl": create_stmt,
        "rows": total,
    }


def fmt_table(table: str, info: dict) -> str:
    lines = []
    lines.append("=" * 78)
    lines.append(f"TABELA: {table}   |   Linhas: {info['rows']}")
    lines.append("=" * 78)

    lines.append("\n[COLUNAS]")
    for c in info["columns"]:
        flags = []
        if c["COLUMN_KEY"] == "PRI":
            flags.append("PK")
        elif c["COLUMN_KEY"] == "UNI":
            flags.append("UNIQUE")
        elif c["COLUMN_KEY"] == "MUL":
            flags.append("INDEX")
        if c["EXTRA"]:
            flags.append(c["EXTRA"])
        flag_s = f" ({', '.join(flags)})" if flags else ""
        comment = f"  -- {c['COLUMN_COMMENT']}" if c["COLUMN_COMMENT"] else ""
        lines.append(
            f"  - {c['COLUMN_NAME']:<28} {c['COLUMN_TYPE']:<22} "
            f"{'NULL' if c['IS_NULLABLE'] == 'YES' else 'NOT NULL':<9}"
            f"{flag_s}{comment}"
        )

    if info["indexes"]:
        lines.append("\n[ÍNDICES]")
        for i in info["indexes"]:
            uniq = "UNIQUE" if not i["NON_UNIQUE"] else "INDEX"
            lines.append(f"  - {i['INDEX_NAME']:<30} {uniq:<7} ({i['cols']})")

    if info["fks"]:
        lines.append("\n[FOREIGN KEYS]")
        for f in info["fks"]:
            lines.append(
                f"  - {f['CONSTRAINT_NAME']}: {f['COLUMN_NAME']} -> "
                f"{f['REFERENCED_TABLE_NAME']}.{f['REFERENCED_COLUMN_NAME']}"
            )

    lines.append("\n[DDL]")
    for l in info["ddl"].splitlines():
        lines.append(f"  {l}")
    lines.append("")
    return "\n".join(lines)


def write_dossier() -> Path:
    started = datetime.now()
    engine = build_engine()
    parts: list[str] = []

    parts.append("=" * 78)
    parts.append("DOSSIÊ DE APRENDIZAGEM DO BANCO — Agente IA / BI Marketing")
    parts.append("=" * 78)
    parts.append(f"Banco     : {config.database}")
    parts.append(f"Host      : {config.host}:{config.port}")
    parts.append(f"Usuário   : {config.user}")
    parts.append(f"Gerado em : {started.isoformat(timespec='seconds')}")
    parts.append("")

    with engine.connect() as conn:
        tables = get_tables(conn)
        parts.append(f"Total de tabelas: {len(tables)}")
        parts.append(f"Tabelas: {', '.join(tables) if tables else '(vazio)'}\n")

        for t in tables:
            try:
                info = get_table_info(conn, t)
                parts.append(fmt_table(t, info))
            except SQLAlchemyError as e:
                parts.append(f"[ERRO] Falha ao introspecionar {t}: {e}\n")

    elapsed = (datetime.now() - started).total_seconds()
    parts.append(f"\nIntrospecção concluída em {elapsed:.2f}s.")

    OUTPUT_FILE.write_text("\n".join(parts), encoding="utf-8")
    return OUTPUT_FILE


def main() -> int:
    try:
        path = write_dossier()
        print(f"[OK] Dossiê gravado em: {path}")
        return 0
    except SQLAlchemyError as e:
        print(f"[ERRO DB] {e}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"[ERRO] {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())