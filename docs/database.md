# Documentação do Banco de Dados — API Segurança SSPDS/CE

Esta documentação descreve a modelagem, o dicionário de dados, as decisões arquiteturais e as instruções para reprodução do banco de dados do projeto de dados abertos da **SSPDS/CE**.

---

## 1. Visão Geral

- **SGBD:** PostgreSQL (v15+)
- **Hospedagem:** Nuvem via [Supabase](https://supabase.com)
- **Schema Padrão:** `public`
- **Padrão de Modelagem:** Tabela unificada para ocorrências criminais (*Single Table Inheritance*) combinada com tabelas de metadados para **rastreabilidade**, **proveniência** e **observabilidade** do pipeline de dados.

---

## 2. Diagrama Entidade-Relacionamento (MER)

```mermaid
erDiagram
    HISTORICO_INGESTOES ||--o{ INFORMACOES_ARQUIVO : "1 execucao descobre/processa N arquivos"
    INFORMACOES_ARQUIVO ||--o{ OCORRENCIAS_CRIMES : "1 arquivo contem N ocorrencias"

    HISTORICO_INGESTOES {
        bigint id PK
        timestamp data_inicio
        timestamp data_fim
        varchar status
        int qtd_arquivos_encontrados
        int qtd_arquivos_processados
        int qtd_arquivos_falhas
        text mensagem_erro
        timestamp criado_em
    }

    INFORMACOES_ARQUIVO {
        bigint id PK
        varchar nome_arquivo
        text url_download
        varchar hash_sha256 UK
        varchar tipo_crime
        varchar periodo_dados
        varchar serie
        int ultimo_mes
        bigint tamanho_bytes
        timestamp data_coleta
        timestamp atualizado_em
        bigint ingestao_id FK
    }

    OCORRENCIAS_CRIMES {
        bigint id PK
        bigint arquivo_id FK
        varchar tipo_crime
        varchar municipio
        varchar ais
        varchar local_fato
        date data_fato
        time hora_fato
        varchar dia_semana
        boolean st_dia_semana_divergente
        boolean st_idade_invalida
        varchar natureza
        varchar meio_empregado
        varchar vitima_genero
        int vitima_idade
        varchar vitima_escolaridade
        varchar vitima_raca
        varchar vitima_orientacao_sexual
        int quantidade_armas
        varchar tipo_entorpecente
        numeric peso_entorpecente_kg
        timestamp criado_em
    }

    API_REQUEST_LOGS {
        bigint id PK
        uuid request_id
        timestamptz requested_at
        varchar method
        varchar endpoint
        smallint status_code
        int duration_ms
        varchar client_type
    }
```

---

## 3. Dicionário de Dados

### 3.1. Tabela: `historico_ingestoes`
Registra cada ciclo de execução do crawler/pipeline, garantindo auditoria e monitoramento do processo diário.

| Coluna | Tipo | Nulo | Padrão | Descrição |
| :--- | :--- | :---: | :--- | :--- |
| `id` | `BIGINT` | Não | Auto-incremental | Chave primária da execução. |
| `data_inicio` | `TIMESTAMPTZ` | Não | `now()` | Data/hora de início da execução do pipeline. |
| `data_fim` | `TIMESTAMPTZ` | Sim | `NULL` | Data/hora de conclusão da rotina. |
| `status` | `VARCHAR(50)` | Não | `'EM_ANDAMENTO'` | Status atual: `'EM_ANDAMENTO'`, `'SUCESSO'`, `'PARCIAL'` (ocorreram falhas durante a ingestão, mas pelo menos um arquivo foi carregado com sucesso ou reconhecido como já ingerido) ou `'FALHA'`. |
| `qtd_arquivos_encontrados` | `INTEGER` | Não | `0` | Quantidade total de links encontrados na SSPDS. |
| `qtd_arquivos_processados` | `INTEGER` | Não | `0` | Quantidade de planilhas lidas e importadas. |
| `qtd_arquivos_falhas` | `INTEGER` | Não | `0` | Quantidade de arquivos com erro de parsing/download. |
| `mensagem_erro` | `TEXT` | Sim | `NULL` | Detalhes/stacktrace em caso de falha. |
| `criado_em` | `TIMESTAMPTZ` | Não | `now()` | Data de registro no banco. |

---

### 3.2. Tabela: `informacoes_arquivo`
Catálogo dos arquivos brutos baixados da SSPDS/CE. Garante transparência pública e controle de versão contra duplicidades e republicações.

| Coluna | Tipo | Nulo | Padrão | Descrição |
| :--- | :--- | :---: | :--- | :--- |
| `id` | `BIGINT` | Não | Auto-incremental | Chave primária do arquivo. |
| `nome_arquivo` | `VARCHAR(255)` | Não | - | Nome original do arquivo (ex: `Furto.xlsx`). |
| `url_download` | `TEXT` | Não | - | URL pública oficial de origem na SSPDS. |
| `hash_sha256` | `VARCHAR(64)` | Não | - | Hash criptográfico único (SHA-256) do arquivo. |
| `tipo_crime` | `VARCHAR(100)` | Não | - | Tipo de indicador, no valor canônico do `ingestion/classifier.py` (ex: `FURTO`, `CRIMES VIOLENTOS LETAIS E INTENCIONAIS - CVLI`, `APREENSÃO DE ENTORPECENTES`). |
| `periodo_dados` | `VARCHAR(50)` | Sim | `NULL` | Ano ou período coberto pela planilha (ex: `2025`, `2026`). Também indica se o processamento do arquivo foi concluído com sucesso: valor preenchido (diferente de `NULL`/`None`) indica ingestão concluída e dados processados; `NULL`/`None` indica ingestão não concluída. |
| `serie` | `VARCHAR(20)` | Não | `'corrente'` | Série do arquivo: `'corrente'` ou `'historica'`. |
| `ultimo_mes` | `INTEGER` | Sim | `NULL` | Último mês disponível na série, de `1` a `12` (ex: `10` = Outubro). |
| `tamanho_bytes` | `BIGINT` | Sim | `NULL` | Tamanho do arquivo em bytes. |
| `data_coleta` | `TIMESTAMPTZ` | Não | `now()` | Data/hora do download. |
| `atualizado_em` | `TIMESTAMPTZ` | Não | `now()` | Data/hora da última alteração no registro. |
| `ingestao_id` | `BIGINT` | Sim | `NULL` | FK vinculada à execução em `historico_ingestoes(id)`. |

---

### 3.3. Tabela: `ocorrencias_crimes`
Tabela unificada que armazena todas as ocorrências de segurança pública extraídas das planilhas oficiais.

| Coluna | Tipo | Nulo | Padrão | Descrição |
| :--- | :--- | :---: | :--- | :--- |
| `id` | `BIGINT` | Não | Auto-incremental | Chave primária da ocorrência. |
| `arquivo_id` | `BIGINT` | Não | - | FK vinculada a `informacoes_arquivo(id)` (`ON DELETE CASCADE`). |
| `tipo_crime` | `VARCHAR(60)` | Não | - | Identificador do crime, no valor canônico do `ingestion/classifier.py` (ex: `FURTO`, `CRIMES VIOLENTOS LETAIS E INTENCIONAIS - CVLI`, `APREENSÃO DE ENTORPECENTES`). |
| `municipio` | `VARCHAR(100)` | Não | - | Município do fato (ex: `Fortaleza`, `Caucaia`). |
| `ais` | `VARCHAR(30)` | Sim | `NULL` | Área Integrada de Segurança (ex: `AIS 01`). |
| `local_fato` | `VARCHAR(150)` | Sim | `NULL` | Tipo de local quando informado (ex: via pública, comércio). |
| `data_fato` | `DATE` | Não | - | Data em que o fato ocorreu. |
| `hora_fato` | `TIME` | Sim | `NULL` | Horário da ocorrência. |
| `dia_semana` | `VARCHAR(30)` | Sim | `NULL` | Dia da semana (ex: `Segunda-feira`). |
| `st_dia_semana_divergente` | `BOOLEAN` | Não | `FALSE` | Indica se o dia da semana informado diverge da data do fato. |
| `st_idade_invalida` | `BOOLEAN` | Não | `FALSE` | Indica se a idade informada na planilha é biologicamente implausível ou inválida (ex: negativa ou superior a 130 anos). |
| `natureza` | `VARCHAR(150)` | Sim | `NULL` | Tipificação detalhada do delito. |
| `meio_empregado` | `VARCHAR(100)` | Sim | `NULL` | Instrumento utilizado (ex: `Arma de fogo`). |
| `vitima_genero` | `VARCHAR(50)` | Sim | `NULL` | Gênero da vítima. |
| `vitima_idade` | `INTEGER` | Sim | `NULL` | Idade da vítima em anos. |
| `vitima_escolaridade` | `VARCHAR(100)` | Sim | `NULL` | Grau de escolaridade da vítima. |
| `vitima_raca` | `VARCHAR(50)` | Sim | `NULL` | Raça/cor da vítima. |
| `vitima_orientacao_sexual`| `VARCHAR(50)` | Sim | `NULL` | Orientação sexual da vítima (crimes de preconceito). |
| `quantidade_armas` | `INTEGER` | Sim | `NULL` | Quantidade de armas apreendidas na ocorrência. |
| `tipo_entorpecente` | `VARCHAR(100)` | Sim | `NULL` | Tipo da droga apreendida (ex: `Cocaína`, `Maconha`). |
| `peso_entorpecente_kg` | `NUMERIC(10,3)` | Sim | `NULL` | Peso da substância apreendida em quilogramas. |
| `criado_em` | `TIMESTAMPTZ` | Não | `now()` | Timestamp de inserção do registro. |

---

### 3.4. Tabela: `api_request_logs`
Armazena o resumo estruturado de cada requisição HTTP processada pela API FastAPI para cálculo de métricas de uso, latência e contabilização do indicador de consultas públicas (excluindo acessos da equipe e de monitoramento).

> [!NOTE]
> A tabela já está criada no banco, mas ainda **não é preenchida pela API**: o middleware de registro de acessos (que vai gerar o `request_id`/`X-Request-ID` e classificar o `client_type`) está pendente em `app/`.

| Coluna | Tipo | Nulo | Padrão | Descrição |
| :--- | :--- | :---: | :--- | :--- |
| `id` | `BIGINT` | Não | Auto-incremental | Chave primária do registro de log (`GENERATED ALWAYS AS IDENTITY`). |
| `request_id` | `UUID` | Não | - | Identificador único da requisição (retornado no header `X-Request-ID`). |
| `requested_at` | `TIMESTAMPTZ` | Não | `now()` | Data e hora em que a requisição foi registrada. |
| `method` | `VARCHAR(10)` | Não | - | Método HTTP utilizado (ex: `GET`, `POST`). |
| `endpoint` | `VARCHAR(255)` | Não | - | Caminho da rota acessada sem query string (ex: `/crimes/`, `/crimes/cvli`, `/historico-ingestoes/`). |
| `status_code` | `SMALLINT` | Não | - | Código de status HTTP retornado (ex: `200`, `404`, `500`). |
| `duration_ms` | `INTEGER` | Não | - | Tempo de processamento da requisição em milissegundos. |
| `client_type` | `VARCHAR(20)` | Não | `'unknown'` | Classificação da origem: `'public'`, `'team'`, `'monitoring'` ou `'unknown'`. |

---

### 3.5. View: `vw_ocorrencias_publicadas`
View de leitura utilizada pela API FastAPI para consultar apenas ocorrências cujos arquivos já concluíram a carga e possuem `periodo_dados` preenchido na tabela `informacoes_arquivo` (`periodo_dados IS NOT NULL AND BTRIM(periodo_dados) <> ''`).

- **Colunas expostas:** Exatamente as mesmas 22 colunas da tabela `ocorrencias_crimes`.
- **Segurança:** Criada com `WITH (security_invoker = true)` para respeitar o RLS das tabelas base, com acesso bloqueado para `PUBLIC`, `anon` e `authenticated` e permissão exclusiva de `SELECT` para `service_role`.

## 4. Decisões Arquiteturais e Justificativas

1. **Tabela Única para Ocorrências (*Single Table*):**  
    - Facilita os endpoints da API (ex: `GET /crimes/?municipio=Fortaleza&data_inicio=2025-01-01&data_fim=2025-12-31`), evitando múltiplos `UNION ALL` entre 13 tabelas distintas.
   - No PostgreSQL, valores `NULL` não consomem espaço em disco adicional além do bitmap de nulos do cabeçalho.
2. **Privacidade, Granularidade Territorial e Campo local_fato:**  
   - A SSPDS/CE geralmente restringe os dados espaciais a **Município** e **AIS** por privacidade. Contudo, em indicadores específicos (como Homofobia e Transfobia), a SSPDS fornece a tipologia do local (ex: via pública, residência, estabelecimento comercial). Por isso, a coluna local_fato é opcional (aceita NULL).
3. **Idempotência por Hash SHA-256:**  
   - A coluna `hash_sha256` na tabela de arquivos impede o reprocessamento de planilhas inalteradas e acusa republicações com correções retroativas feitas pelo órgão emissor.
4. **Integridade Referencial com `ON DELETE CASCADE`:**  
   - Se uma planilha antiga for removida ou substituída por uma versão revisada, a exclusão do arquivo remove automaticamente todas as ocorrências filhas, evitando inconsistências e dados fantasmas.

5. **Segurança de Acesso e Gateway Único (Zero Trust para `anon`):**
   - Acesso anônimo direto (`anon`) via Data API do Supabase desabilitado por padrão.
   - Todo o tráfego de leitura e consumo dos dados deve passar obrigatoriamente pela API FastAPI (onde residem logs, rate limiting e regras de negócio).
   - Apenas o papel interno (`service_role`) e o usuário administrativo (`postgres`) possuem permissões de escrita e leitura direta no banco.

6. **Métricas de Uso Sem Exposição de Dados Pessoais (`api_request_logs`):**
   - Registra apenas metadados operacionais (`method`, `endpoint`, `status_code`, `duration_ms`, `client_type`), sem coletar endereços IP, cabeçalhos HTTP, tokens ou parâmetros sensíveis (em conformidade com a LGPD).
   - A restrição `CHECK (client_type IN ('public', 'team', 'monitoring', 'unknown'))` garante que apenas consultas elegíveis sejam contabilizadas nas métricas públicas do projeto, separando testes da equipe e verificações de saúde (*healthchecks*).

---

## 5. Índices de Otimização

Para assegurar tempos de resposta abaixo de 50ms na API FastAPI, foram definidos os seguintes índices:

```sql
-- Paginação global por data mais recente e desempate por id (Keyset Pagination)
CREATE INDEX idx_crimes_data_id_desc ON public.ocorrencias_crimes(data_fato DESC, id DESC);

-- Filtro territorial por município
CREATE INDEX idx_crimes_municipio ON public.ocorrencias_crimes(municipio);

-- Filtro territorial por AIS
CREATE INDEX idx_crimes_ais ON public.ocorrencias_crimes(ais);

-- Otimização de joins e integridade referencial com a tabela de arquivos
CREATE INDEX idx_crimes_arquivo_id ON public.ocorrencias_crimes(arquivo_id);
CREATE INDEX idx_informacoes_arquivo_ingestao_id ON public.informacoes_arquivo(ingestao_id);

-- Otimização de consultas de métricas de uso da API por período e tipo de cliente
CREATE INDEX idx_api_request_logs_requested_at ON public.api_request_logs(requested_at);
CREATE INDEX idx_api_request_logs_client_date ON public.api_request_logs(client_type, requested_at);

-- Paginação e filtro combinado por tipo de crime, data mais recente e desempate por id
CREATE INDEX idx_crimes_tipo_data_id_desc ON public.ocorrencias_crimes(tipo_crime, data_fato DESC, id DESC);
```

---

## 6. Script DDL Completo (Reprodução do Schema)

```sql
-- 1. Tabela de Auditoria de Ingestões
CREATE TABLE public.historico_ingestoes (
    id BIGINT GENERATED ALWAYS AS IDENTITY NOT NULL,
    data_inicio TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    data_fim TIMESTAMPTZ,
    status VARCHAR(50) NOT NULL DEFAULT 'EM_ANDAMENTO'
    CONSTRAINT historico_ingestoes_status_check
    CHECK (
        status IN (
            'EM_ANDAMENTO',
            'SUCESSO',
            'PARCIAL',
            'FALHA'
        )
    ),
    qtd_arquivos_encontrados INTEGER NOT NULL DEFAULT 0,
    qtd_arquivos_processados INTEGER NOT NULL DEFAULT 0,
    qtd_arquivos_falhas INTEGER NOT NULL DEFAULT 0,
    mensagem_erro TEXT,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT historico_ingestoes_pkey PRIMARY KEY (id)
);

-- 2. Tabela de Metadados dos Arquivos Baixados
CREATE TABLE public.informacoes_arquivo (
    id BIGINT GENERATED ALWAYS AS IDENTITY NOT NULL,
    nome_arquivo VARCHAR(255) NOT NULL,
    url_download TEXT NOT NULL,
    hash_sha256 VARCHAR(64) NOT NULL UNIQUE,
    tipo_crime VARCHAR(100) NOT NULL,
    periodo_dados VARCHAR(50),
    serie VARCHAR(20) NOT NULL DEFAULT 'corrente'
      CONSTRAINT informacoes_arquivo_serie_check
      CHECK (serie IN ('corrente', 'historica')),
    ultimo_mes INTEGER
      CONSTRAINT informacoes_arquivo_ultimo_mes_check
      CHECK (ultimo_mes BETWEEN 1 AND 12),
    tamanho_bytes BIGINT,
    data_coleta TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ingestao_id BIGINT,
    CONSTRAINT informacoes_arquivo_pkey PRIMARY KEY (id),
    CONSTRAINT informacoes_arquivo_ingestao_id_fkey FOREIGN KEY (ingestao_id) 
        REFERENCES public.historico_ingestoes(id) ON DELETE SET NULL
);

-- 3. Tabela Unificada de Ocorrências dos Crimes
CREATE TABLE public.ocorrencias_crimes (
    id BIGINT GENERATED ALWAYS AS IDENTITY NOT NULL,
    arquivo_id BIGINT NOT NULL,
    tipo_crime VARCHAR(60) NOT NULL,
    municipio VARCHAR(100) NOT NULL,
    ais VARCHAR(30),
    local_fato VARCHAR(150),
    data_fato DATE NOT NULL,
    hora_fato TIME,
    dia_semana VARCHAR(30),
    st_dia_semana_divergente BOOLEAN NOT NULL DEFAULT FALSE,
    st_idade_invalida BOOLEAN NOT NULL DEFAULT FALSE,
    natureza VARCHAR(150),
    meio_empregado VARCHAR(100),
    vitima_genero VARCHAR(50),
    vitima_idade INTEGER,
    vitima_escolaridade VARCHAR(100),
    vitima_raca VARCHAR(50),
    vitima_orientacao_sexual VARCHAR(50),
    quantidade_armas INTEGER,
    tipo_entorpecente VARCHAR(100),
    peso_entorpecente_kg NUMERIC(10, 3),
    criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ocorrencias_crimes_pkey PRIMARY KEY (id),
    CONSTRAINT ocorrencias_crimes_arquivo_id_fkey FOREIGN KEY (arquivo_id) 
        REFERENCES public.informacoes_arquivo(id) ON DELETE CASCADE
);

-- 4. Tabela de Métricas e Logs de Requisições da API
CREATE TABLE public.api_request_logs (
    id BIGINT GENERATED ALWAYS AS IDENTITY NOT NULL,
    request_id UUID NOT NULL,
    requested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    method VARCHAR(10) NOT NULL,
    endpoint VARCHAR(255) NOT NULL,
    status_code SMALLINT NOT NULL,
    duration_ms INTEGER NOT NULL,
    client_type VARCHAR(20) NOT NULL DEFAULT 'unknown'
        CHECK (
            client_type IN (
                'public',
                'team',
                'monitoring',
                'unknown'
            )
        ),
    CONSTRAINT api_request_logs_pkey PRIMARY KEY (id)
);

-- 5. Criação dos Índices Estratégicos
CREATE INDEX idx_informacoes_arquivo_ingestao_id ON public.informacoes_arquivo(ingestao_id);
CREATE INDEX idx_crimes_arquivo_id ON public.ocorrencias_crimes(arquivo_id);
CREATE INDEX idx_crimes_data_id_desc ON public.ocorrencias_crimes(data_fato DESC, id DESC);
CREATE INDEX idx_crimes_municipio ON public.ocorrencias_crimes(municipio);
CREATE INDEX idx_crimes_ais ON public.ocorrencias_crimes(ais);
CREATE INDEX idx_api_request_logs_requested_at ON public.api_request_logs(requested_at);
CREATE INDEX idx_api_request_logs_client_date ON public.api_request_logs(client_type, requested_at);
CREATE INDEX idx_crimes_tipo_data_id_desc ON public.ocorrencias_crimes(tipo_crime, data_fato DESC, id DESC);

-- 6. Segurança a Nível de Linha (RLS - Row Level Security)
ALTER TABLE public.historico_ingestoes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.informacoes_arquivo ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ocorrencias_crimes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.api_request_logs ENABLE ROW LEVEL SECURITY;

-- 7. Permissões Explícitas para a Data API (Apenas Backend / Service Role)
-- Bloqueio total para 'anon' (sem comandos GRANT para anon)
-- Permissão total apenas para serviços autenticados internos
GRANT SELECT, INSERT, UPDATE, DELETE ON public.historico_ingestoes TO service_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.informacoes_arquivo TO service_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.ocorrencias_crimes TO service_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.api_request_logs TO service_role;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO service_role;

-- 8. View de Consumo da API (Ocorrências de Arquivos Publicados)
CREATE OR REPLACE VIEW public.vw_ocorrencias_publicadas
WITH (security_invoker = true) AS
SELECT
    oc.id,
    oc.arquivo_id,
    oc.tipo_crime,
    oc.municipio,
    oc.ais,
    oc.local_fato,
    oc.data_fato,
    oc.hora_fato,
    oc.dia_semana,
    oc.st_dia_semana_divergente,
    oc.st_idade_invalida,
    oc.natureza,
    oc.meio_empregado,
    oc.vitima_genero,
    oc.vitima_idade,
    oc.vitima_escolaridade,
    oc.vitima_raca,
    oc.vitima_orientacao_sexual,
    oc.quantidade_armas,
    oc.tipo_entorpecente,
    oc.peso_entorpecente_kg,
    oc.criado_em
FROM public.ocorrencias_crimes AS oc
INNER JOIN public.informacoes_arquivo AS ia
    ON ia.id = oc.arquivo_id
WHERE ia.periodo_dados IS NOT NULL
  AND BTRIM(ia.periodo_dados) <> '';

REVOKE ALL ON public.vw_ocorrencias_publicadas FROM PUBLIC, anon, authenticated;
GRANT SELECT ON public.vw_ocorrencias_publicadas TO service_role;
```

---

## 7. Camada de Acesso a Dados (`database/`)

A integração da aplicação Python (API e Ingestion) com o banco de dados Supabase é centralizada no pacote `database/`, que encapsula a conexão autenticada via `service_role`, as operações CRUD, o registro de logs estruturados (`logging_system`) e o tratamento de exceções.

### Estrutura de Arquivos

```text
database/
├── __init__.py        # Inicializador do pacote
├── config.py          # Leitura e validação de variáveis de ambiente (.env)
├── exceptions.py      # Exceções customizadas da camada de banco de dados
└── repository.py      # Funções de conexão, leitura, inserção, atualização, exclusão e contagem
```

---

### 7.1. `database/config.py`

Carrega e valida as variáveis de ambiente obrigatórias do arquivo `.env` utilizando `python-dotenv`.

#### `get_variavel_ambiente(nome_variavel: str) -> str`
- **Descrição:** Recupera o valor de uma variável de ambiente obrigatória, removendo espaços extras nas extremidades.
- **Parâmetros:**
  - `nome_variavel` (`str`): Nome da chave no arquivo `.env` (ex: `'SUPABASE_URL'`, `'SUPABASE_KEY'`).
- **Retorno:** `str` — O valor atribuído à variável de ambiente.
- **Exceções:**
  - `VariavelAmbienteNaoEncontrada`: Disparada caso a variável não exista ou esteja vazia.

---

### 7.2. `database/exceptions.py`

Define as exceções customizadas de domínio para padronizar o tratamento de falhas no acesso ao banco:

- **`VariavelAmbienteNaoEncontrada(Exception)`**: Disparada quando uma variável de ambiente obrigatória (`SUPABASE_URL` ou `SUPABASE_KEY`) não é encontrada. Armazena o atributo `nome_variavel`.
- **`ErroConexaoBanco(Exception)`**: Disparada quando não é possível inicializar o cliente ou estabelecer comunicação com o Supabase.
- **`ErroOperacaoBanco(Exception)`**: Disparada quando uma operação de leitura (`consulta`, `consulta_paginada`), inserção (`insercao`), atualização (`atualizacao`), exclusão (`exclusao`) ou contagem (`contagem`) falha no banco de dados. Armazena os atributos `operacao`, `tabela` e `detalhe` (mensagem técnica opcional da exceção original).

---

### 7.3. `database/repository.py`

Módulo principal responsável pelas operações de conexão e persistência no Supabase, utilizando `httpx.Client(timeout=10.0)` e o logger `database.repository`. Na inicialização, os loggers `httpx` e `httpcore` são ajustados para o nível `WARNING` para evitar poluição de logs `INFO` durante inserções em lote.

#### `criar_cliente_supabase() -> Client`
- **Descrição:** Inicializa e retorna o cliente de conexão com o Supabase utilizando `SUPABASE_URL` e `SUPABASE_KEY`, configurando o cliente HTTP (`httpx`) com timeout explícito de 10 segundos.
- **Parâmetros:** Nenhum.
- **Retorno:** `Client` — Instância autenticada do cliente Supabase.
- **Exceções:**
  - `VariavelAmbienteNaoEncontrada`: Se `SUPABASE_URL` ou `SUPABASE_KEY` não estiverem definidas.
  - `ErroConexaoBanco`: Se ocorrer falha ao inicializar o cliente do Supabase.

#### `validar_conexao(cliente: Optional[Client] = None) -> bool`
- **Descrição:** Valida se a conexão com o banco de dados está ativa realizando uma consulta leve (`SELECT id LIMIT 1`) na tabela `historico_ingestoes`.
- **Parâmetros:**
  - `cliente` (`Optional[Client]`): Instância opcional do cliente Supabase já criada. Caso omitido, um novo cliente é instanciado automaticamente.
- **Retorno:** `bool` — `True` se a comunicação com o banco ocorrer com sucesso.
- **Exceções:**
  - `VariavelAmbienteNaoEncontrada`: Se `cliente` não for informado e faltar variável de ambiente ao criar a conexão.
  - `ErroConexaoBanco`: Se houver falha na comunicação ou autenticação com o banco de dados.

#### `consultar_registros(tabela: str, filtros: Optional[Dict[str, Any]] = None, limite: Optional[int] = None, coluna_data: Optional[str] = None, data_inicio: Optional[Any] = None, data_fim: Optional[Any] = None, colunas: str = "*", cliente: Optional[Client] = None) -> List[Dict[str, Any]]`
- **Descrição:** Realiza uma operação de leitura (`SELECT`) em uma tabela do banco com suporte a filtros de igualdade, intervalo de datas e limite de registros.
- **Parâmetros:**
  - `tabela` (`str`): Nome da tabela a ser consultada no banco de dados.
  - `filtros` (`Optional[Dict[str, Any]]`): Dicionário opcional de pares `{coluna: valor}` para filtrar os registros por igualdade (`WHERE coluna = valor`).
  - `limite` (`Optional[int]`): Quantidade máxima de registros a serem retornados (deve ser maior que zero).
  - `coluna_data` (`Optional[str]`): Nome da coluna temporal a ser utilizada no filtro por intervalo (ex: `'data_fato'`, `'data_coleta'`).
  - `data_inicio` (`Optional[Any]`): Data ou carimbo temporal inicial do intervalo inclusivo (`WHERE coluna >= data_inicio`).
  - `data_fim` (`Optional[Any]`): Data ou carimbo temporal final do intervalo inclusivo (`WHERE coluna <= data_fim`).
  - `colunas` (`str`): Colunas a serem selecionadas separadas por vírgula (padrão `'*'`).
  - `cliente` (`Optional[Client]`): Instância opcional do cliente Supabase.
- **Retorno:** `List[Dict[str, Any]]` — Lista de dicionários representando os registros encontrados.
- **Exceções:**
  - `ValueError`: Se o nome da tabela for vazio ou se `limite` for menor ou igual a zero.
  - `ErroOperacaoBanco`: Se ocorrer falha durante a execução da consulta no Supabase.

#### Constantes de Paginação
- `LIMITE_PADRAO_PAGINACAO = 100`: Quantidade padrão de itens retornados por página quando `limite` é omitido.
- `LIMITE_MAXIMO_PAGINACAO = 500`: Teto máximo permitido por página (garante que `limite + 1` permaneça abaixo do limite padrão de 1000 linhas do PostgREST/Supabase).

#### `consultar_registros_paginados(tabela: str, filtros: Optional[Dict[str, Any]] = None, filtros_in: Optional[Dict[str, Sequence[Any]]] = None, limite: int = LIMITE_PADRAO_PAGINACAO, cursor: Optional[Dict[str, Any]] = None, coluna_cursor: str = "id", coluna_ordenacao: str = "data_fato", coluna_data: Optional[str] = None, data_inicio: Optional[Any] = None, data_fim: Optional[Any] = None, colunas: str = "*", cliente: Optional[Client] = None) -> Dict[str, Any]`
- **Descrição:** Realiza leitura paginada (`SELECT`) usando a estratégia **Keyset / Cursor Pagination com cursor composto**. A ordenação é decrescente pela coluna de ordenação (`coluna_ordenacao`, padrão `data_fato`) e, como critério de desempate, pela coluna de cursor (`coluna_cursor`, padrão `id`): `ORDER BY data_fato DESC, id DESC`. Assim, os fatos **mais recentes** vêm primeiro (e não mais os últimos registros inseridos). Quando `cursor` é informado, aplica o filtro composto `WHERE data_fato < :data OR (data_fato = :data AND id < :id)` (implementado com `.or_()` do PostgREST). Aplica a técnica `limite + 1` para calcular `has_next` e `next_cursor` em uma única ida ao banco, sem `COUNT` adicional.
- **Parâmetros:**
  - `tabela` (`str`): Nome da tabela ou view a ser consultada.
  - `filtros` (`Optional[Dict[str, Any]]`): Dicionário de pares `{coluna: valor}` para igualdade (`WHERE coluna = valor`).
  - `filtros_in` (`Optional[Dict[str, Sequence[Any]]]`): Dicionário de pares `{coluna: sequencia}` para filtro por inclusão (`WHERE coluna IN (...)`), útil em consultas multi-tipo como `/crimes/operacionais` e `/crimes/vitimas`.
  - `limite` (`int`): Quantidade máxima de registros na página (padrão `100`, máximo `500`).
  - `cursor` (`Optional[Dict[str, Any]]`): **Cursor composto** com os valores da coluna de ordenação e da coluna de desempate do último item da página anterior, no formato `{"data_fato": "2026-08-20", "id": 103}`. O valor da coluna de ordenação deve ser uma string não vazia e o `id`, um inteiro `> 0`. Omitir na primeira página.
  - `coluna_cursor` (`str`): Coluna inteira de desempate usada na ordenação e no cursor (padrão `'id'`). Deve ser única.
  - `coluna_ordenacao` (`str`): Coluna principal da ordenação (padrão `'data_fato'`). Deve ser diferente de `coluna_cursor`.
  - `coluna_data` (`Optional[str]`): Coluna temporal para filtro de intervalo (`'data_fato'`, `'criado_em'`).
  - `data_inicio` / `data_fim` (`Optional[Any]`): Limites inclusivos (`>=` / `<=`) sobre `coluna_data`.
  - `colunas` (`str`): Colunas selecionadas separadas por vírgula (padrão `'*'`); se explícitas, devem incluir `coluna_ordenacao` e `coluna_cursor`.
  - `cliente` (`Optional[Client]`): Instância opcional do cliente Supabase.
- **Retorno:** `Dict[str, Any]` no padrão:
  ```json
  {
    "items": [ ... ],
    "pagination": {
      "limit": 100,
      "next_cursor": { "data_fato": "2026-08-20", "id": 105420 },
      "has_next": true
    }
  }
  ```
  (`next_cursor` é `null` quando `has_next` é `false`. Para buscar a próxima página, repasse o `next_cursor` recebido no parâmetro `cursor`.)
- **Exceções:**
  - `ValueError`: Se `tabela`, `coluna_cursor` ou `coluna_ordenacao` forem vazias ou iguais entre si; se `colunas` for vazia ou não incluir `coluna_ordenacao` e `coluna_cursor`; se `limite` estiver fora de `1..500` (`bool` ou não inteiro); se `cursor` não for um dicionário, não contiver as chaves de `coluna_ordenacao` e `coluna_cursor`, tiver data vazia/não textual ou `id` `<= 0`/`bool`/não inteiro; ou se `filtros_in` for vazio ou escalar.
  - `ErroOperacaoBanco`: Se ocorrer falha na execução da consulta ou se as colunas necessárias para montar o cursor não estiverem presentes no retorno quando houver próxima página.

> [!NOTE]
> **Mudança de contrato (cursor composto):** antes, o cursor era um inteiro (`id` do último item) e a ordenação era apenas `id DESC`. Agora o cursor é um objeto `{coluna_ordenacao, coluna_cursor}` e a ordenação é `data_fato DESC, id DESC`. Cursores inteiros antigos passam a ser rejeitados com `ValueError`. Como os registros são carregados por arquivo (série histórica e corrente), ordenar só por `id` não garantia os fatos mais recentes primeiro; a ordenação por data atende ao feedback de usuários externos (avaliação de 24/11).

#### `inserir_registros(tabela: str, dados: Union[Dict[str, Any], List[Dict[str, Any]]], cliente: Optional[Client] = None) -> List[Dict[str, Any]]`
- **Descrição:** Realiza a inserção (`INSERT`) de um único registro ou de múltiplos registros em lote em uma tabela do banco.
- **Parâmetros:**
  - `tabela` (`str`): Nome da tabela onde os dados serão inseridos.
  - `dados` (`Union[Dict[str, Any], List[Dict[str, Any]]]`): Dicionário (para 1 registro) ou lista de dicionários (para inserção em lote).
  - `cliente` (`Optional[Client]`): Instância opcional do cliente Supabase.
- **Retorno:** `List[Dict[str, Any]]` — Lista contendo os registros recém-inseridos retornados pelo banco (incluindo os `id`s gerados).
- **Exceções:**
  - `ValueError`: Se o nome da tabela for vazio ou se `dados` estiver vazio.
  - `ErroOperacaoBanco`: Se ocorrer falha de integridade, violação de constraint (`CHECK`, `UNIQUE`, `FOREIGN KEY`) ou erro de comunicação com o Supabase.

#### `atualizar_registro(tabela: str, id_registro: int, novos_dados: Dict[str, Any], coluna_id: str = "id", cliente: Optional[Client] = None) -> List[Dict[str, Any]]`
- **Descrição:** Realiza a atualização (`UPDATE`) de um registro específico filtrado pela sua chave identificadora.
- **Parâmetros:**
  - `tabela` (`str`): Nome da tabela onde o registro será atualizado.
  - `id_registro` (`int`): Valor do identificador único do registro a ser modificado.
  - `novos_dados` (`Dict[str, Any]`): Dicionário contendo as colunas e os novos valores a serem atualizados.
  - `coluna_id` (`str`): Nome da coluna identificadora usada no filtro (padrão `'id'`).
  - `cliente` (`Optional[Client]`): Instância opcional do cliente Supabase.
- **Retorno:** `List[Dict[str, Any]]` — Lista contendo o registro atualizado retornado pelo banco.
- **Exceções:**
  - `ValueError`: Se o nome da tabela for vazio ou se `novos_dados` estiver vazio.
  - `ErroOperacaoBanco`: Se ocorrer falha durante a atualização no Supabase.
#### `excluir_arquivo(id_arquivo: int, cliente: Optional[Client] = None) -> List[Dict[str, Any]]`
- **Descrição:** Realiza a exclusão (`DELETE`) de um registro da tabela `informacoes_arquivo` a partir do seu ID. A operação é idempotente (retorna `[]` com log `WARNING` caso o ID não exista) e remove automaticamente as ocorrências vinculadas em `ocorrencias_crimes` via `ON DELETE CASCADE`.
- **Parâmetros:**
  - `id_arquivo` (`int`): Identificador único do arquivo a ser excluído (inteiro maior que zero).
  - `cliente` (`Optional[Client]`): Instância opcional do cliente Supabase.
- **Retorno:** `List[Dict[str, Any]]` — Lista contendo o registro excluído ou lista vazia caso o ID não exista.
- **Exceções:**
  - `ValueError`: Se `id_arquivo` não for um inteiro válido ou for menor ou igual a zero.
  - `ErroOperacaoBanco`: Se ocorrer falha de integridade, permissão ou comunicação durante a exclusão no Supabase.

#### `contar_ocorrencias_por_arquivo(arquivo_id: int, cliente: Optional[Client] = None) -> int`
- **Descrição:** Conta a quantidade exata de ocorrências vinculadas a um arquivo específico na tabela `ocorrencias_crimes`, utilizando `select("id", count="exact", head=True)` para evitar o tráfego desnecessário de registros no corpo HTTP.
- **Parâmetros:**
  - `arquivo_id` (`int`): Identificador único do arquivo cujas ocorrências serão contadas (inteiro maior que zero).
  - `cliente` (`Optional[Client]`): Instância opcional do cliente Supabase.
- **Retorno:** `int` — Total de ocorrências vinculadas ao `arquivo_id` (retorna `0` caso não existam ocorrências para o ID).
- **Exceções:**
  - `ValueError`: Se `arquivo_id` não for um inteiro válido ou for menor ou igual a zero.
  - `ErroOperacaoBanco`: Se ocorrer falha de comunicação/consulta ao Supabase ou se o banco retornar `count=None`.