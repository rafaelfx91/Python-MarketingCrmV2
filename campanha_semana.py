"""
campanha_semana.py
------------------
Cruza o cardápio da semana com os favoritos de cada cliente e gera 4 relatórios:
  relatorios/campanha/ativos_semana.txt
  relatorios/campanha/inativos_semana.txt
  relatorios/campanha/sem_telefone_ativos.txt
  relatorios/campanha/sem_telefone_inativos.txt

Regras:
  - Cliente entra só se algum favorito está no cardápio da semana.
  - Ordenado por valor histórico (maior primeiro).
  - Categoria por recência:
      Ativo          (<= 45 dias)     -> aviso simples
      Inativo curto  (46 a 120 dias)  -> aviso + desconto
      Inativo longo  (> 120 dias)     -> combo com brinde
  - Duplicatas agrupadas por telefone SÓ quando o nome também é parecido.
  - Telefone formatado como (19) 99669-1812.
  - Sem telefone vai para arquivo próprio.

Uso:
    python campanha_semana.py
"""
from __future__ import annotations

import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

CARDAPIO_JSON = BASE_DIR / "relatorios" / "cardapio_estruturado.json"
CLIENTES_DIR  = BASE_DIR / "relatorios" / "clientes"
ATIVOS_DIR    = CLIENTES_DIR / "ativos"
INATIVOS_DIR  = CLIENTES_DIR / "inativos"
CAMPANHA_DIR  = BASE_DIR / "relatorios" / "campanha"
CAMPANHA_DIR.mkdir(parents=True, exist_ok=True)

DIAS_ATIVO          = 45
DIAS_INATIVO_CURTO  = 120

STOPWORDS = {"DE", "DA", "DO", "DAS", "DOS", "AO", "A", "O",
             "COM", "E", "EM", "PARA", "POR", "NO", "NA"}


# ---------------------------------------------------------------------
# Normalização
# ---------------------------------------------------------------------

def normalizar(s: str) -> str:
    if not s:
        return ""
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^A-Za-z0-9 ]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip().upper()
    return s


def palavras_significativas(s: str) -> set[str]:
    return {p for p in normalizar(s).split() if p and p not in STOPWORDS}


def match_produtos(a: str, b: str) -> bool:
    na, nb = normalizar(a), normalizar(b)
    if not na or not nb:
        return False
    if na in nb or nb in na:
        return True
    pa, pb = palavras_significativas(a), palavras_significativas(b)
    if not pa or not pb:
        return False
    comuns = pa & pb
    if len(comuns) < 2:
        return False
    return len(comuns) >= 0.6 * min(len(pa), len(pb))


def nomes_parecidos(a: str, b: str) -> bool:
    """
    Verifica se dois nomes são provavelmente a mesma pessoa.
    Critério: primeiras 5 letras normalizadas iguais OU um contém o outro.
    """
    na, nb = normalizar(a), normalizar(b)
    if not na or not nb:
        return False
    if na[:5] == nb[:5]:
        return True
    return na in nb or nb in na


def formatar_telefone(tel: str) -> str:
    """
    Recebe qualquer coisa tipo '19996691812', '19996691812.0', '5519996691812'.
    Retorna '(19) 99669-1812' quando possível, senão o valor original limpo.
    """
    if not tel:
        return "(sem telefone)"
    s = str(tel).strip().replace(".0", "").replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
    if not s.isdigit():
        return tel.strip()
    # Remove DDI 55 se existir e sobrar 11 dígitos
    if s.startswith("55") and len(s) == 13:
        s = s[2:]
    if len(s) == 11:
        return f"({s[:2]}) {s[2:7]}-{s[7:]}"
    if len(s) == 10:
        return f"({s[:2]}) {s[2:6]}-{s[6:]}"
    return s


# ---------------------------------------------------------------------
# Leitura do cardápio
# ---------------------------------------------------------------------

def carregar_cardapio(caminho: Path) -> dict:
    if not caminho.exists():
        raise SystemExit(f"[ERRO] Cardápio não encontrado: {caminho}. Rode planejador_cardapio.py antes.")
    import json
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    indice = []
    for d in dados["dias"]:
        for it in d["itens"]:
            indice.append({
                "produto": it["produto"],
                "dia":     d["dia_semana"],
                "data":    d["data"],
                "data_br": d["data_br"],
            })
    return {"meta": dados, "indice": indice}


# ---------------------------------------------------------------------
# Leitura do txt de cliente
# ---------------------------------------------------------------------

RE_NOME_ID    = re.compile(r"^(?P<nome>.+?)\s+\(ID\s+(?P<id>\d+)\)\s*$")
RE_TELEFONE   = re.compile(r"^Telefone:\s*(?P<tel>.+)$")
RE_ULTIMA     = re.compile(r"^Última compra:\s*(?P<data>\S+)\s+\((?P<dias>\d+)\s+dias atrás\)")
RE_TOTAL      = re.compile(r"^Total no período:\s*R\$\s*(?P<valor>[\d\.,]+)\s+em\s+(?P<qtd>\d+)\s+compras")
RE_FIDELIDADE = re.compile(r"->\s*(?P<fid>.+)$")
RE_FAVORITO   = re.compile(r"^\s+\d+\.\s+(?P<rotulo>[^:]+)\s*:\s*(?P<produto>.+?)\s{2,}\(")


def parse_cliente(caminho: Path) -> dict | None:
    linhas = caminho.read_text(encoding="utf-8").splitlines()
    if not linhas:
        return None

    dados = {
        "arquivo": caminho.name,
        "nome": None, "id": None, "telefone": None,
        "ultima_compra": None, "dias_sem_comprar": None,
        "total_gasto": 0.0, "qtd_compras": 0, "fidelidade": "Não-fiel",
        "favoritos": [],
    }

    secao = None
    for linha in linhas:
        m = RE_NOME_ID.match(linha.strip())
        if m and dados["id"] is None:
            dados["nome"] = m.group("nome").strip()
            dados["id"]   = int(m.group("id"))
            continue
        m = RE_TELEFONE.match(linha.strip())
        if m:
            dados["telefone"] = m.group("tel").strip()
            continue
        m = RE_ULTIMA.match(linha.strip())
        if m:
            dados["ultima_compra"] = m.group("data")
            dados["dias_sem_comprar"] = int(m.group("dias"))
            continue
        m = RE_TOTAL.match(linha.strip())
        if m:
            dados["total_gasto"] = float(m.group("valor").replace(",", ""))
            dados["qtd_compras"] = int(m.group("qtd"))
            continue
        if "Intervalo médio" in linha:
            m = RE_FIDELIDADE.search(linha)
            if m:
                dados["fidelidade"] = m.group("fid").strip()
            continue
        if linha.strip().startswith("FAVORITOS"):
            secao = "favoritos"; continue
        if linha.strip().startswith("HISTÓRICO"):
            secao = "historico"; continue
        if secao == "favoritos":
            m = RE_FAVORITO.match(linha)
            if m:
                dados["favoritos"].append(m.group("produto").strip())

    if dados["id"] is None:
        return None
    return dados


# ---------------------------------------------------------------------
# Agrupamento por telefone + nome parecido
# ---------------------------------------------------------------------

def chave_telefone(tel: str) -> str | None:
    """Normaliza telefone para 11 dígitos puros, ou None se inválido."""
    if not tel or tel == "(sem telefone)":
        return None
    s = re.sub(r"\D", "", str(tel))
    if s.startswith("55") and len(s) == 13:
        s = s[2:]
    return s if len(s) >= 10 else None


def agrupar_clientes(clientes: list[dict]) -> list[dict]:
    """
    Agrupa clientes com mesmo telefone E nomes parecidos.
    """
    grupos: list[dict] = []

    for c in clientes:
        tel_norm = chave_telefone(c["telefone"])
        if not tel_norm:
            grupos.append(c)
            continue

        encaixado = False
        for g in grupos:
            if chave_telefone(g["telefone"]) == tel_norm and nomes_parecidos(g["nome"], c["nome"]):
                # Merge
                if len(c["nome"]) > len(g["nome"]):
                    g["nome"] = c["nome"]
                # favoritos: união mantendo ordem
                for f in c["favoritos"]:
                    if f not in g["favoritos"]:
                        g["favoritos"].append(f)
                g["total_gasto"] += c["total_gasto"]
                g["qtd_compras"] += c["qtd_compras"]
                if c["ultima_compra"] and (not g["ultima_compra"] or c["ultima_compra"] > g["ultima_compra"]):
                    g["ultima_compra"] = c["ultima_compra"]
                    g["dias_sem_comprar"] = c["dias_sem_comprar"]
                g["ids"].append(c["id"])
                encaixado = True
                break

        if not encaixado:
            c["ids"] = [c["id"]]
            grupos.append(c)

    return grupos


# ---------------------------------------------------------------------
# Cruzamento com o cardápio
# ---------------------------------------------------------------------

def enriquecer_com_match(cliente: dict, indice_cardapio: list[dict]) -> dict:
    """
    Retorna dict:
      matches:       itens dele que estão no cardápio
      tambem_gosta:  favoritos dele que NÃO estão no cardápio, máx 3
    """
    matches = []
    ja_casados: set[str] = set()
    for favorito in cliente["favoritos"]:
        for item in indice_cardapio:
            if match_produtos(favorito, item["produto"]):
                chave = item["produto"]
                if chave in ja_casados:
                    break
                matches.append({
                    "favorito": favorito,
                    "prato_cardapio": item["produto"],
                    "dia": item["dia"],
                    "data": item["data"],
                    "data_br": item["data_br"],
                })
                ja_casados.add(chave)
                break

    # Também gosta = favoritos que não geraram match
    favoritos_casados = {m["favorito"] for m in matches}
    tambem = []
    for f in cliente["favoritos"]:
        if f in favoritos_casados:
            continue
        if f in tambem:
            continue
        tambem.append(f)
        if len(tambem) >= 3:
            break

    return {"matches": matches, "tambem_gosta": tambem}


def categoria_oferta(dias: int | None) -> tuple[str, str]:
    if dias is None:
        return ("Inativo longo", "combo com brinde")
    if dias <= DIAS_ATIVO:
        return ("Ativo", "aviso simples")
    if dias <= DIAS_INATIVO_CURTO:
        return ("Inativo curto", "aviso + desconto pequeno")
    return ("Inativo longo", "combo com brinde")


def sugestao_mensagem(cliente: dict, matches: list[dict]) -> str:
    nome_curto = (cliente["nome"] or "").split()[0].title()
    prato = matches[0]["prato_cardapio"]
    _, tipo = categoria_oferta(cliente["dias_sem_comprar"])
    if tipo == "aviso simples":
        return f"Oi {nome_curto}! Hoje tem {prato}. Te espero!"
    if tipo == "aviso + desconto pequeno":
        return (f"Oi {nome_curto}! Sentimos sua falta. "
                f"Hoje tem {prato} com 15% de desconto pra você. "
                f"Válido só hoje!")
    return (f"Oi {nome_curto}! Faz tempo que não te vemos. "
            f"Hoje tem {prato} e, se pedir, ganha uma sobremesa de brinde. "
            f"Bora?")


# ---------------------------------------------------------------------
# Render
# ---------------------------------------------------------------------

def render_campanha(clientes: list[dict], titulo: str) -> str:
    por_dia: dict[str, list[dict]] = {}
    for c in clientes:
        dia = c["matches"][0]["dia"]
        data_br = c["matches"][0]["data_br"]
        por_dia.setdefault(f"{dia} {data_br}", []).append(c)

    ordem = ["Domingo", "Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado"]
    def chave_ordem(s):
        for i, d in enumerate(ordem):
            if s.startswith(d):
                return i
        return 99
    dias_ordenados = sorted(por_dia.keys(), key=chave_ordem)

    linhas = []
    linhas.append("=" * 70)
    linhas.append(titulo)
    linhas.append(f"Gerado em: {datetime.now().isoformat(timespec='seconds')}")
    linhas.append("=" * 70)
    linhas.append("")

    total = 0
    for chave in dias_ordenados:
        grupo = por_dia[chave]
        grupo.sort(key=lambda x: x["total_gasto"], reverse=True)
        linhas.append(f"=== {chave.upper()} ===")
        linhas.append("")
        for c in grupo:
            m = c["matches"][0]
            cat, tipo = categoria_oferta(c["dias_sem_comprar"])
            tel = c["telefone"]
            linhas.append(f"  {c['nome']}   {tel}")
            linhas.append(f"    ID {c['id']}  |  {cat} ({c['dias_sem_comprar']} dias sem comprar)")
            linhas.append(f"    Favorito dele no cardápio: {m['prato_cardapio']}")
            if c["tambem_gosta"]:
                linhas.append(f"    Também gosta: {', '.join(c['tambem_gosta'])}")
            linhas.append(f"    Oferta: {tipo}")
            linhas.append(f"    Mensagem: \"{sugestao_mensagem(c, c['matches'])}\"")
            linhas.append("")
            total += 1
        linhas.append("")

    linhas.append("-" * 70)
    linhas.append(f"TOTAL: {total} clientes")
    return "\n".join(linhas)


def render_sem_telefone(clientes: list[dict], titulo: str) -> str:
    linhas = []
    linhas.append("=" * 70)
    linhas.append(titulo)
    linhas.append(f"Gerado em: {datetime.now().isoformat(timespec='seconds')}")
    linhas.append("=" * 70)
    linhas.append("")
    linhas.append("Clientes sem telefone cadastrado. Cadastrar antes de disparar campanha.")
    linhas.append("Ordenado por valor histórico (maior primeiro).")
    linhas.append("")

    clientes.sort(key=lambda x: x["total_gasto"], reverse=True)
    for c in clientes:
        cat, _ = categoria_oferta(c["dias_sem_comprar"])
        linhas.append(
            f"  ID {c['id']:<6}  |  {c['nome'][:40]:<40}  |  "
            f"{cat:<15}  |  {c['dias_sem_comprar']:>4} dias  |  "
            f"R$ {c['total_gasto']:>10,.2f}"
        )

    linhas.append("")
    linhas.append("-" * 70)
    linhas.append(f"TOTAL: {len(clientes)} clientes sem telefone")
    return "\n".join(linhas)


# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------

def processar_pasta(pasta: Path, indice_cardapio: list[dict]) -> tuple[list, list]:
    """Retorna (com_match, sem_telefone)."""
    com_match = []
    sem_telefone = []
    if not pasta.exists():
        return com_match, sem_telefone

    for arq in sorted(pasta.glob("*.txt")):
        if arq.name.startswith("_"):
            continue
        c = parse_cliente(arq)
        if not c:
            continue
        enriquecido = enriquecer_com_match(c, indice_cardapio)
        if not enriquecido["matches"]:
            continue
        c["matches"] = enriquecido["matches"]
        c["tambem_gosta"] = enriquecido["tambem_gosta"]
        # formata telefone
        c["telefone"] = formatar_telefone(c["telefone"]) if c["telefone"] else "(sem telefone)"
        if c["telefone"] == "(sem telefone)":
            sem_telefone.append(c)
        else:
            com_match.append(c)
    return com_match, sem_telefone


def main() -> int:
    print(f"[1/4] Lendo cardápio: {CARDAPIO_JSON}")
    card = carregar_cardapio(CARDAPIO_JSON)
    print(f"      {len(card['indice'])} itens no cardápio")

    print("[2/4] Lendo clientes...")
    ativos_raw,   sem_tel_ativos   = processar_pasta(ATIVOS_DIR,   card["indice"])
    inativos_raw, sem_tel_inativos = processar_pasta(INATIVOS_DIR, card["indice"])

    print("[3/4] Agrupando duplicatas...")
    ativos   = agrupar_clientes(ativos_raw)
    inativos = agrupar_clientes(inativos_raw)

    # Reclassifica: cliente em ativos com recência > DIAS_ATIVO vai pra inativos
    ativos_final, inativos_final = [], list(inativos)
    for c in ativos:
        if c["dias_sem_comprar"] is not None and c["dias_sem_comprar"] > DIAS_ATIVO:
            inativos_final.append(c)
        else:
            ativos_final.append(c)

    print(f"      Ativos: {len(ativos_final)}  |  Inativos: {len(inativos_final)}")
    print(f"      Sem telefone -> ativos: {len(sem_tel_ativos)}  |  inativos: {len(sem_tel_inativos)}")

    print("[4/4] Escrevendo relatórios...")
    (CAMPANHA_DIR / "ativos_semana.txt").write_text(
        render_campanha(ativos_final, "CAMPANHA DA SEMANA — CLIENTES ATIVOS"),
        encoding="utf-8")
    (CAMPANHA_DIR / "inativos_semana.txt").write_text(
        render_campanha(inativos_final, "CAMPANHA DA SEMANA — CLIENTES INATIVOS"),
        encoding="utf-8")
    (CAMPANHA_DIR / "sem_telefone_ativos.txt").write_text(
        render_sem_telefone(sem_tel_ativos, "SEM TELEFONE — CLIENTES ATIVOS"),
        encoding="utf-8")
    (CAMPANHA_DIR / "sem_telefone_inativos.txt").write_text(
        render_sem_telefone(sem_tel_inativos, "SEM TELEFONE — CLIENTES INATIVOS"),
        encoding="utf-8")

    print("[OK] Relatórios gravados em:", CAMPANHA_DIR)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())