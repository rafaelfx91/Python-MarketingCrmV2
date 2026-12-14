# =========================================================
# config.py — Configuração do Agente IA / BI Marketing
# Banco: simplesolution_pravc (ERP Build Solutions)
# =========================================================

# --- Conexão MySQL ---
database = "base1"
host     = "localhost"
port     = 3306
user     = "admin"
password = "123"

# =========================================================
# Mapeamento das tabelas de venda
# Baseado no aprendizagemBanco.txt (introspecção real)
# =========================================================

# --- Tabelas principais ---
TABELA_VENDAS   = "pdvlcto_cad"     # cabeçalho da venda (PDV / Retaguarda)
TABELA_ITENS    = "pdv_produto"     # itens da venda
TABELA_CLIENTES = "cliente_cad"     # cadastro de clientes

# --- Colunas da tabela de vendas (cabeçalho) ---
COL_VENDA_ID       = "pdvLcto_ID"            # PK
COL_VENDA_DATA     = "pdvLcto_DTEMISSAO"     # datetime da venda
COL_VENDA_CLIENTE  = "pdvLcto_CLIENTE"       # FK cliente
COL_VENDA_TOTAL    = "pdvLcto_VALORTOTAL"    # valor total (com desconto)
COL_VENDA_TIPO     = "pdvLcto_TIPO"          # V=Venda, O=Orçamento, C=Consignação, N=NFCe Avulsa, F=Fiscal
COL_VENDA_STATUS   = "pdvLcto_STATUS"        # C=Concluído, D=Digitando, A=Alteração
COL_VENDA_PREVENDA = "pdvLcto_PREVENDA"      # S=Pré-venda, N=Venda efetiva

# --- Colunas da tabela de itens ---
COL_ITEM_VENDA_ID     = "pdvProd_NROLCTOID"           # FK -> pdvlcto_cad.pdvLcto_ID
COL_ITEM_PRODUTO      = "pdvProd_PRODUTOID"           # FK -> produto_cad.prod_ID
COL_ITEM_PRODUTO_NOME = "pdvProd_PRODUTODESCRICAO"    # descrição no momento da venda
COL_ITEM_QTD          = "pdvProd_QTD"                 # quantidade
COL_ITEM_VALOR        = "pdvProd_VALORCOMDESCONTO"    # valor unitário já com desconto
COL_ITEM_TOTAL        = "pdvProd_VALORTOTAL"          # total da linha (qtd × valor com desconto)

# --- Colunas da tabela de clientes ---
COL_CLIENTE_ID   = "cli_ID"
COL_CLIENTE_NOME = "cli_NOMERAZAO"

# =========================================================
# Filtros de venda real
# Aplicados em TODAS as queries de agregação para excluir
# orçamentos, pré-vendas, consignações e registros cancelados.
# =========================================================
FILTRO_VENDA_REAL = """
    {alias}.`{tipo}`     = 'V'
AND {alias}.`{status}`   = 'C'
AND {alias}.`{preven}`   = 'N'
""".format(
    alias="v",
    tipo=COL_VENDA_TIPO,
    status=COL_VENDA_STATUS,
    preven=COL_VENDA_PREVENDA,
)