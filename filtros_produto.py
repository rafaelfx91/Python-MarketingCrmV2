"""
filtros_produto.py
------------------
Listas de exclusão e funções de validação.

- eh_item_valido()        -> produto entra em análise/cardápio?
- eh_refeicao()           -> produto é REFEIÇÃO? (usado nos favoritos)
- eh_excluido_sempre()    -> helper interno
"""

# Nomes exatos que nunca entram (tamanhos/variações)
EXCLUIR_EXATOS = {
    "MARMITA P", "MARMITA M", "MARMITA G", "MARMITA GG", "MARMITA XG",
    "MARMITA FAMILIAR", "MARMITA ESPECIAL", "MARMITA EXECUTIVA",
    "MARMITA TAMANHO P", "MARMITA TAMANHO M", "MARMITA TAMANHO G",
    "FAMILIAR PARA 3",
}

# Termos que, se presentes no nome, excluem o item da análise
EXCLUIR_CONTEM = [
    # Bebidas
    "COCA", "GUARANA", "GUARANÁ", "FANTA", "SPRITE", "PEPSI",
    "KUAT", "SUKITA", "SCHWEPPES", "REFRIGERANTE", "REFRIG",
    "SUCO", "AGUA", "ÁGUA", "CERVEJA", "CHOPP", "VINHO",
    "ENERGETICO", "ENERGÉTICO", "ISOTONICO", "ISOTÔNICO",
    "CHA ", "CHÁ ", "CAFE", "CAFÉ",
    "LATA", "GARRAFA", "2 LTS", "2L", "1 LTS", "1L",
    "600ML", "350ML",
    # Sobremesas / doces
    "SOBREMESA", "DOCE", "PUDIM", "GELATINA", "BOLO",
    "SORVETE", "ACAI", "AÇAÍ", "TRUFA", "BROWNIE", "COOKIE",
    "BRIGADEIRO", "BEIJINHO", "TORTA", "CAKE", "MOUSSE",
    # Taxas / embalagens
    "TAXA", "ENTREGA", "EMBALAGEM", "SACOLA",
    "COPO", "GUARDANAPO", "GARFO", "FACA",
]


def eh_excluido_sempre(nome: str) -> bool:
    """True se o item é tamanho/bebida/doce/taxa (nunca entra em análise)."""
    if not nome:
        return True
    nome_up = nome.strip().upper()
    if nome_up in EXCLUIR_EXATOS:
        return True
    for termo in EXCLUIR_CONTEM:
        if termo.upper() in nome_up:
            return True
    return False


def eh_item_valido(nome: str) -> bool:
    """Usado no planejador_cardapio.py e no histórico do cliente."""
    return not eh_excluido_sempre(nome)


def eh_refeicao(nome: str) -> bool:
    """
    Usado nos FAVORITOS do cliente.
    Hoje é a mesma regra de eh_item_valido, mas deixo separada
    para o dia em que a gente quiser ser mais restritivo (ex: só prato principal).
    """
    return eh_item_valido(nome)