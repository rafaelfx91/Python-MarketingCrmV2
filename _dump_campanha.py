"""
_dump_campanha.py
Inspeção do formato real dos txts de campanha.
NÃO faz parte do pipeline. Só lê e despeja um resumo num txt.

Uso:
    python _dump_campanha.py

Saída:
    relatorios/campanha/_dump_formato.txt
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
PASTA = RAIZ / "relatorios" / "campanha"
ARQUIVOS = ["ativos_semana.txt", "inativos_semana.txt"]
DESTINO = PASTA / "_dump_formato.txt"

# quantas linhas olhar
N_INICIO = 60
N_FIM = 40
N_CONTEXTO = 12   # linhas antes/depois de um match especial


def separador(titulo: str) -> str:
    linha = "=" * 78
    return f"\n{linha}\n{titulo}\n{linha}\n"


def dump_arquivo(nome: str, out: list[str]) -> None:
    p = PASTA / nome
    out.append(separador(f"ARQUIVO: {nome}"))

    if not p.exists():
        out.append(f"[!] não existe: {p}\n")
        return

    linhas = p.read_text(encoding="utf-8").splitlines()
    total = len(linhas)
    out.append(f"caminho : {p}")
    out.append(f"linhas  : {total}\n")

    # --- PRIMEIRAS N ---
    out.append(separador(f"{nome} — PRIMEIRAS {N_INICIO} LINHAS"))
    for i, l in enumerate(linhas[:N_INICIO], 1):
        out.append(f"{i:>5} | {l}")
    out.append("")

    # --- ÚLTIMAS N ---
    ini = max(0, total - N_FIM)
    out.append(separador(f"{nome} — ÚLTIMAS {N_FIM} LINHAS (a partir da {ini+1})"))
    for i, l in enumerate(linhas[ini:], ini + 1):
        out.append(f"{i:>5} | {l}")
    out.append("")

    # --- 1º bloco com "tamb" (Também gosta / Tambem) ---
    idx = next((i for i, l in enumerate(linhas) if "tamb" in l.lower()), None)
    if idx is not None:
        a = max(0, idx - N_CONTEXTO)
        b = min(total, idx + N_CONTEXTO)
        out.append(separador(
            f"{nome} — 1º 'também' na linha {idx+1}  (contexto {a+1}..{b})"
        ))
        for i, l in enumerate(linhas[a:b], a + 1):
            out.append(f"{i:>5} | {l}")
        out.append("")
    else:
        out.append(f"[.] {nome}: nenhuma linha com 'tamb'\n")

    # --- 1º bloco "sem telefone" ---
    idx = next(
        (i for i, l in enumerate(linhas)
         if "sem telefone" in l.lower()),
        None,
    )
    if idx is not None:
        a = max(0, idx - N_CONTEXTO)
        b = min(total, idx + N_CONTEXTO)
        out.append(separador(
            f"{nome} — 1º 'sem telefone' na linha {idx+1}  (contexto {a+1}..{b})"
        ))
        for i, l in enumerate(linhas[a:b], a + 1):
            out.append(f"{i:>5} | {l}")
        out.append("")
    else:
        out.append(f"[.] {nome}: nenhuma linha com 'sem telefone'\n")

    # --- linhas "marcadoras" úteis pro parser ---
    marcadores = {
        "=== (dia)":       [i for i, l in enumerate(linhas, 1) if l.startswith("=== ")],
        "ID ":             [i for i, l in enumerate(linhas, 1) if l.strip().startswith("ID ")],
        "Favorito dele":   [i for i, l in enumerate(linhas, 1) if "Favorito dele" in l],
        "Favorita dela":   [i for i, l in enumerate(linhas, 1) if "Favorita dela" in l],
        "Favoritos":       [i for i, l in enumerate(linhas, 1) if "Favorito" in l],
        "Também":          [i for i, l in enumerate(linhas, 1) if "tamb" in l.lower()],
        "Inativo":         [i for i, l in enumerate(linhas, 1) if "Inativo" in l],
        "Ativo":           [i for i, l in enumerate(linhas, 1) if "Ativo" in l],
        "(sem telefone)":  [i for i, l in enumerate(linhas, 1) if "sem telefone" in l.lower()],
        "vazio":           [i for i, l in enumerate(linhas, 1) if l.strip() == ""],
    }
    out.append(separador(f"{nome} — LINHAS-MARCADORAS (índices)"))
    for nome_m, lst in marcadores.items():
        out.append(f"{nome_m:<18} -> {len(lst):>4} ocorrências  | primeiras 5: {lst[:5]}")
    out.append("")


def main() -> int:
    if not PASTA.exists():
        print(f"[!] pasta não encontrada: {PASTA}")
        return 1

    out: list[str] = []
    out.append("DUMP DE FORMATO — CAMPANHA DA SEMANA")
    out.append(f"pasta: {PASTA}")
    out.append("")

    for nome in ARQUIVOS:
        dump_arquivo(nome, out)

    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    DESTINO.write_text("\n".join(out), encoding="utf-8")

    print(f"[OK] gerado: {DESTINO}")
    print(f"     linhas : {len(out)}")
    print(f"     bytes  : {DESTINO.stat().st_size}")
    return 0


if __name__ == "__main__":
    sys.exit(main())