from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import agregador
import overview
import relatorio_90d
import relatorio_anual
from db import build_engine


def main() -> int:
    engine = build_engine()

    print("[1/4] Agregando...")
    ini, fim = agregador.rodar_agregacao(engine)
    print(f"      janela processada: {ini} -> {fim}")

    print("[2/4] Relatorio 90d...")
    print("      ", relatorio_90d.gerar(engine, fim))

    print("[3/4] Relatorio anual...")
    print("      ", relatorio_anual.gerar(engine))

    print("[4/4] Overview do agente...")
    print("      ", overview.gerar(engine))

    print("[OK] Concluido.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())