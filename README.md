# 🍽️ Python-MarketingCRM

Sistema em Python para análise de vendas, planejamento inteligente de cardápios semanais (evitando repetições dentro do mesmo mês), segmentação de clientes (ativos e inativos) e geração automatizada de listas para campanhas de marketing.

---

## 📋 Índice

- [Pré-requisitos e Dependências](#-pré-requisitos-e-dependências)
- [Estrutura do Projeto](#-estrutura-do-projeto)
- [Configuração do Banco de Dados (MySQL)](#-configuração-do-banco-de-dados-mysql)
- [Instalação do Ambiente Python](#-instalação-do-ambiente-python)
- [Validação de Conexão](#-validação-de-conexão)
- [Fluxo de Uso (Passo a Passo)](#-fluxo-de-uso-passo-a-passo)
  - [1. Pipeline Base (Agregados e Relatórios)](#1-pipeline-base-agregados-e-relatórios)
  - [2. Planejador de Cardápio](#2-planejador-de-cardápio)
  - [3. Relatório de Clientes](#3-relatório-de-clientes)
  - [4. Campanha da Semana](#4-campanha-da-semana)
- [Referência Rápida de Argumentos](#-referência-rápida-de-argumentos)
- [Diagnóstico e Troubleshooting](#-diagnóstico-e-troubleshooting)
- [Resumo Diário/Semanal (Cola Rápida)](#-resumo-diáriosemanal-cola-rápida)

---

## 🛠️ Pré-requisitos e Dependências

- **Sistema Operacional:** Linux (Ubuntu/Debian recomendados)
- **Python:** 3.8+
- **Banco de Dados:** MySQL Server

### Principais bibliotecas Python (`requirements.txt`)
```text
numpy==2.5.4
pandas==3.0.6
PyMySQL==1.2.3
python-dateutil==2.9.0.post0
six==1.17.0
SQLAlchemy==2.1.4
typing_extensions==4.16.0
```

---

## 📂 Estrutura do Projeto

Certifique-se de que os arquivos principais estejam na raiz do diretório:

```text
Python-MarketingCRM/
├── config.py                 # Configurações de conexão com o banco de dados
├── db.py                     # Engine SQLAlchemy e gerenciamento de conexão
├── db_introspect.py          # Script auxiliar para inspeção do schema do banco
├── filtros_produto.py        # Regras de filtragem de produtos
├── main.py                   # Pipeline principal (agregados e relatórios gerais)
├── planejador_cardapio.py    # Gerador de cardápio semanal baseado em histórico
├── cliente_relatorio.py      # Segmentação e geração de perfis de clientes
├── campanha_semana.py        # Cruzamento de cardápio + clientes para disparos
├── requirements.txt          # Dependências do projeto
└── relatorios/               # Diretório gerado automaticamente com as saídas
    ├── clientes/
    │   ├── ativos/
    │   ├── inativos/
    │   └── snapshots/
    └── campanha/
```

---

## 🗄️ Configuração do Banco de Dados (MySQL)

Execute os passos abaixo apenas na primeira configuração da máquina:

1. **Instale e inicie o MySQL Server:**
   ```bash
   sudo apt update
   sudo apt install mysql-server -y
   sudo systemctl enable mysql
   sudo systemctl start mysql
   ```

2. **Verifique o status e a porta (padrão `3306`):**
   ```bash
   sudo systemctl status mysql
   sudo ss -tlnp | grep mysql
   ```

3. **Crie o banco de dados e configure o usuário:**
   ```bash
   sudo mysql
   ```
   Dentro do console do MySQL, execute:
   ```sql
   CREATE DATABASE IF NOT EXISTS simplesolution_pravc CHARACTER SET utf8mb4;
   CREATE USER IF NOT EXISTS 'root'@'localhost' IDENTIFIED BY '123';
   GRANT ALL PRIVILEGES ON simplesolution_pravc.* TO 'root'@'localhost';
   FLUSH PRIVILEGES;
   EXIT;
   ```

4. **Importe o backup/dump (caso possua o arquivo `.sql`):**
   ```bash
   mysql -u root -p simplesolution_pravc < /caminho/do/dump.sql
   ```

5. **Configure o arquivo `config.py`:**
   ```python
   database = "simplesolution_pravc"
   host     = "localhost"
   port     = 3306  # Ajuste caso o passo 2 mostre outra porta
   user     = "root"
   password = "123"
   ```

---

## 🐍 Instalação do Ambiente Python

1. **Acesse a pasta do projeto e ative o ambiente virtual:**
   ```bash
   cd ~/Desktop/Python-MarketingCRM
   python3 -m venv .venv
   source .venv/bin/activate
   ```
   > O terminal deve exibir `(.venv)` antes do prompt.

2. **Instale as dependências:**
   ```bash
   pip install -r requirements.txt
   ```
   *(Ou instale manualmente: `pip install sqlalchemy pymysql pandas`)*

---

## 🔌 Validação de Conexão

Sempre que configurar uma nova máquina, valide se o Python consegue se comunicar com o MySQL antes de rodar os scripts:

```bash
python -c "from db import build_engine; from sqlalchemy import text; e=build_engine(); print(e.connect().execute(text('SELECT 1')).scalar())"
```
- **Saída esperada:** `1`
- Se ocorrer erro, revise o `config.py` e o status do serviço `mysql` antes de prosseguir.

---

## 🚀 Fluxo de Uso (Passo a Passo)

### 1. Pipeline Base (Agregados e Relatórios)
Processa os dados brutos de vendas e gera a visão geral para análise:
```bash
python main.py
```
**Saídas geradas em `relatorios/`:**
- `relatorio_vendas_90d.txt`
- `relatorio_estrategico_anual.txt`
- `overview_agente.txt`

---

### 2. Planejador de Cardápio
Gera o cardápio semanal buscando produtos que tiveram bom desempenho no mesmo mês em anos anteriores, garantindo que os pratos não se repitam dentro do mesmo mês.

- **Primeira semana do mês (com reset de histórico):**
  ```bash
  python planejador_cardapio.py --mes 2026-10 --data-inicio 2026-10-11 --reset
  ```
- **Semanas seguintes do mesmo mês (mantém histórico para não repetir pratos):**
  ```bash
  python planejador_cardapio.py --mes 2026-10
  ```
- **Virada de mês (libera todos os pratos novamente):**
  ```bash
  python planejador_cardapio.py --mes 2026-11 --reset
  ```

**Saídas geradas em `relatorios/`:**
- `cardapio_semana.txt` (visualização formatada)
- `cardapio_estruturado.json`
- `cardapio_semana.json` (controle de estado interno)

---

### 3. Relatório de Clientes
Classifica a base entre clientes **ativos** e **inativos**, gerando arquivos individuais por cliente e índices gerais.

- **Execução normal** (atualiza apenas clientes que sofreram alterações):
  ```bash
  python cliente_relatorio.py
  ```
- **Forçar reescrita total** (use na primeira execução ou após alterar regras de negócio):
  ```bash
  python cliente_relatorio.py --forcar
  ```
- **Forçar snapshot histórico** (salva cópia semanal fora da segunda-feira):
  ```bash
  python cliente_relatorio.py --snapshot
  ```

**Saídas geradas em `relatorios/clientes/`:**
- `ativos/` e `inativos/`: Um arquivo `.txt` detalhado por cliente (ex: `11_marina_macarini.txt`).
- `ativos/_indice_ativos.txt` e `inativos/_indice_inativos.txt`: Listas consolidadas.
- `snapshots/`: Histórico semanal da base.

---

### 4. Campanha da Semana
Cruza o cardápio gerado na etapa 2 com o perfil de consumo dos clientes da etapa 3 para criar listas segmentadas de divulgação:

```bash
python campanha_semana.py
```

**Saídas geradas em `relatorios/campanha/`:**
- `ativos_semana.txt` — Clientes ativos com telefone cadastrado.
- `inativos_semana.txt` — Clientes inativos com telefone cadastrado (foco em reativação).
- `sem_telefone_ativos.txt` — Clientes ativos sem contato cadastrado.
- `sem_telefone_inativos.txt` — Clientes inativos sem contato cadastrado.

---

## ⚙️ Referência Rápida de Argumentos

| Script | Argumento | Obrigatório | Descrição |
| :--- | :--- | :---: | :--- |
| `planejador_cardapio.py` | `--mes YYYY-MM` | Sim | Mês alvo para busca de histórico sazonal (ex: `2026-10`). |
| `planejador_cardapio.py` | `--data-inicio YYYY-MM-DD` | Não | Data de início da semana (**deve ser um domingo**). Se omitido, usa o próximo domingo. |
| `planejador_cardapio.py` | `--reset` | Não | Limpa o histórico de pratos já utilizados no mês. |
| `cliente_relatorio.py` | `--forcar` | Não | Sobrescreve todos os arquivos `.txt` de clientes, mesmo sem alterações. |
| `cliente_relatorio.py` | `--snapshot` | Não | Força a criação de um snapshot histórico na data atual. |
| `campanha_semana.py` | *(nenhum)* | — | Executa diretamente lendo o cardápio e os relatórios de clientes atuais. |

---

## 🔍 Diagnóstico e Troubleshooting

Caso precise verificar a estrutura do banco de dados ou investigar falhas de consulta:

- **Listar todas as tabelas do banco:**
  ```bash
  python -c "from db import build_engine; from sqlalchemy import text; e=build_engine(); [print(' -', r[0]) for r in e.connect().execute(text('SHOW TABLES'))]"
  ```

- **Gerar relatório da estrutura (schema) das tabelas:**
  ```bash
  python db_introspect.py
  ```

---

## 📌 Resumo Diário/Semanal (Cola Rápida)

Ordem padrão de execução para gerar uma nova campanha semanal:

```bash
# 1. Acessar diretório e ativar ambiente
cd ~/Desktop/Python-MarketingCRM
source .venv/bin/activate

# 2. Garantir que o MySQL está rodando
sudo systemctl start mysql

# 3. Rodar pipeline de dados e gerar cardápio/relatórios
python main.py
python planejador_cardapio.py --mes 2026-10 --data-inicio 2026-10-11
python cliente_relatorio.py
python campanha_semana.py

# 4. Visualizar resultados finais
cat relatorios/cardapio_semana.txt
cat relatorios/campanha/ativos_semana.txt
cat relatorios/campanha/inativos_semana.txt
```