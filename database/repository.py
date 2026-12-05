import logging
from typing import Any, Dict, List, Optional, Sequence, Union
import httpx
from supabase import Client, ClientOptions, create_client

from logging_system.logging_config import configure_logging
from database.config import get_variavel_ambiente
from database.exceptions import (
    ErroConexaoBanco,
    ErroOperacaoBanco,
    VariavelAmbienteNaoEncontrada,
)
from datetime import date, datetime

configure_logging()
logger = logging.getLogger("database.repository")
# Silencia os logs de requisição (INFO) do httpx e httpcore
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

LIMITE_PADRAO_PAGINACAO = 100
LIMITE_MAXIMO_PAGINACAO = 500


def criar_cliente_supabase() -> Client:
    """
    Inicializa e retorna o cliente de conexão com o Supabase
    configurando o cliente HTTP (httpx) com timeout explícito de 10 segundos.

    Args:
        Nenhum.

    Returns:
        Client: Instância autenticada do cliente Supabase.

    Raises:
        VariavelAmbienteNaoEncontrada: Se as variáveis obrigatórias 'SUPABASE_URL'
            ou 'SUPABASE_KEY' não estiverem definidas no ambiente.
        ErroConexaoBanco: Se ocorrer falha ao inicializar o cliente do Supabase.
    """
    try:
        url = get_variavel_ambiente("SUPABASE_URL")
        key = get_variavel_ambiente("SUPABASE_KEY")
        opcoes = ClientOptions(httpx_client=httpx.Client(timeout=10.0))
        cliente = create_client(url, key, options=opcoes)
        logger.info("Cliente Supabase inicializado com sucesso")
        return cliente
    except VariavelAmbienteNaoEncontrada as e:
        logger.error("Configuração ausente ao conectar ao banco: %s", e)
        raise
    except Exception as e:
        logger.error("Erro ao inicializar cliente Supabase: %s", type(e).__name__)
        raise ErroConexaoBanco("Não foi possível inicializar o cliente do Supabase.") from e


def validar_conexao(cliente: Optional[Client] = None) -> bool:
    """
    Valida se a conexão com o banco de dados está ativa realizando uma leitura leve.

    Args:
        cliente (Optional[Client]): Instância opcional do cliente Supabase já criada.
            Caso omitido, um novo cliente será instanciado automaticamente.

    Returns:
        bool: True se a comunicação com o banco ocorrer com sucesso.

    Raises:
        VariavelAmbienteNaoEncontrada: Se 'cliente' não for informado e faltar
            variável de ambiente ao criar a conexão.
        ErroConexaoBanco: Se houver falha na comunicação ou autenticação com o banco.
    """
    db = cliente or criar_cliente_supabase()
    try:
        db.table("historico_ingestoes").select("id").limit(1).execute()
        logger.info("Conexão com o banco de dados validada com sucesso")
        return True
    except Exception as e:
        logger.error("Falha ao validar conexão com o banco de dados erro=%s", e)
        raise ErroConexaoBanco("Falha na comunicação com o banco de dados.") from e


def consultar_registros(
    tabela: str,
    filtros: Optional[Dict[str, Any]] = None,
    limite: Optional[int] = None,
    coluna_data: Optional[str] = None,      # Ex: "data_fato"
    data_inicio: Optional[Any] = None,      # Ex: "2026-01-01"
    data_fim: Optional[Any] = None,
    colunas: str = "*",
    cliente: Optional[Client] = None,
) -> List[Dict[str, Any]]:
    """
    Realiza leitura (SELECT) em uma tabela do banco com filtros e limite opcionais.

    Args:
        tabela (str): Nome da tabela a ser consultada no banco de dados.
        filtros (Optional[Dict[str, Any]]): Dicionário de pares {coluna: valor}
            para filtrar os registros por igualdade.
        limite (Optional[int]): Quantidade máxima de registros a serem retornados
            (deve ser maior que zero).
        coluna_data (Optional[str]): Nome da coluna temporal a ser utilizada no
            filtro por intervalo (ex: 'data_fato', 'data_coleta').
        data_inicio (Optional[Any]): Data ou carimbo temporal inicial do intervalo
            inclusivo (WHERE coluna >= data_inicio).
        data_fim (Optional[Any]): Data ou carimbo temporal final do intervalo
            inclusivo (WHERE coluna <= data_fim).
        colunas (str): Colunas a serem selecionadas separadas por vírgula (padrão '*').
        cliente (Optional[Client]): Instância opcional do cliente Supabase.

    Returns:
        List[Dict[str, Any]]: Lista de dicionários representando os registros encontrados.

    Raises:
        ValueError: Se o nome da tabela for vazio ou se o limite for menor ou igual a zero.
        ErroOperacaoBanco: Se ocorrer falha na execução da consulta junto ao Supabase.
    """
    if not tabela or not tabela.strip():
        logger.error("Tentativa de consulta com nome de tabela vazio")
        raise ValueError("O nome da tabela não pode ser vazio.")

    if limite is not None and limite <= 0:
        logger.error("Tentativa de consulta com limite inválido limite=%s", limite)
        raise ValueError("O limite da consulta deve ser maior que zero.")

    db = cliente or criar_cliente_supabase()

    try:
        query = db.table(tabela).select(colunas)

        if filtros:
            for coluna, valor in filtros.items():
                query = query.eq(coluna, valor)
        if coluna_data:
            if data_inicio is not None:
                query = query.gte(coluna_data, str(data_inicio))
            if data_fim is not None:
                query = query.lte(coluna_data, str(data_fim))

        if limite is not None:
            query = query.limit(limite)

        resposta = query.execute()
        dados = resposta.data or []
        logger.info(
            "Consulta concluída tabela=%s registros_retornados=%s",
            tabela,
            len(dados),
        )
        return dados
    except Exception as e:
        logger.error(
            "Erro na operação de consulta tabela=%s erro=%s",
            tabela,
            e,
        )
        raise ErroOperacaoBanco("consulta", tabela, detalhe=str(e)) from e


def _normalizar_data_cursor(valor: Any) -> str:
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError(
            "O valor da coluna de ordenação no cursor deve ser uma string de data válida."
        )
    texto = valor.strip()
    try:
        date.fromisoformat(texto)
    except ValueError:
        try:
            datetime.fromisoformat(texto.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(
                "O valor da coluna de ordenação no cursor deve estar no formato ISO-8601."
            ) from exc
    return texto


def consultar_registros_paginados(
    tabela: str,
    filtros: Optional[Dict[str, Any]] = None,
    filtros_in: Optional[Dict[str, Sequence[Any]]] = None,
    limite: int = LIMITE_PADRAO_PAGINACAO,
    cursor: Optional[Dict[str, Any]] = None,
    coluna_cursor: str = "id",
    coluna_ordenacao: str = "data_fato",
    coluna_data: Optional[str] = None,
    data_inicio: Optional[Any] = None,
    data_fim: Optional[Any] = None,
    colunas: str = "*",
    cliente: Optional[Client] = None,
) -> Dict[str, Any]:
    """
    Realiza leitura paginada (SELECT) usando Keyset / Cursor Pagination.

    A ordenação é decrescente pela coluna de ordenação e, em seguida,
    pela coluna de cursor como critério de desempate.

    Exemplo:
        ORDER BY data_fato DESC, id DESC

    Utiliza a técnica limite + 1 para determinar has_next sem executar
    uma consulta adicional de contagem.

    Args:
        tabela (str): Nome da tabela ou view consultada.
        filtros (Optional[Dict[str, Any]]): Filtros de igualdade.
        filtros_in (Optional[Dict[str, Sequence[Any]]]): Filtros de inclusão.
        limite (int): Quantidade máxima de registros por página.
        cursor (Optional[Dict[str, Any]]): Cursor composto contendo os valores
            da coluna de ordenação e da coluna de desempate.
            Exemplo: {"data_fato": "2026-08-20", "id": 103}.
        coluna_cursor (str): Coluna de desempate (padrão 'id').
        coluna_ordenacao (str): Coluna principal da ordenação
            (padrão 'data_fato').
        coluna_data (Optional[str]): Coluna temporal usada nos filtros
            por intervalo.
        data_inicio (Optional[Any]): Limite inferior inclusivo.
        data_fim (Optional[Any]): Limite superior inclusivo.
        colunas (str): Colunas selecionadas (padrão '*').
        cliente (Optional[Client]): Instância opcional do cliente Supabase.

    Returns:
        Dict[str, Any]:
            {
                "items": [...],
                "pagination": {
                    "limit": int,
                    "next_cursor": {
                        "data_fato": str,
                        "id": int
                    } | None,
                    "has_next": bool
                }
            }

    Raises:
        ValueError: Se os parâmetros fornecidos forem inválidos.
        ErroOperacaoBanco: Se ocorrer falha na consulta.
    """

    if not isinstance(tabela, str) or not tabela.strip():
        logger.error("Tentativa de consulta paginada com nome de tabela vazio")
        raise ValueError("O nome da tabela não pode ser vazio.")

    if not isinstance(coluna_cursor, str) or not coluna_cursor.strip():
        logger.error("Tentativa de consulta paginada com coluna_cursor vazia")
        raise ValueError("A coluna de cursor não pode ser vazia.")

    coluna_cursor_normalizada = coluna_cursor.strip()

    if not isinstance(coluna_ordenacao, str) or not coluna_ordenacao.strip():
        logger.error("Tentativa de consulta paginada com coluna_ordenacao vazia")
        raise ValueError("A coluna de ordenação não pode ser vazia.")

    coluna_ordenacao_normalizada = coluna_ordenacao.strip()

    if coluna_cursor_normalizada == coluna_ordenacao_normalizada:
        raise ValueError(
            "A coluna de ordenação e a coluna de cursor devem ser diferentes."
        )

    if not isinstance(colunas, str) or not colunas.strip():
        logger.error("Tentativa de consulta paginada com seleção de colunas vazia")
        raise ValueError("As colunas selecionadas não podem ser vazias.")

    colunas_normalizadas = colunas.strip()

    if colunas_normalizadas != "*":
        colunas_lista = [
            coluna.strip()
            for coluna in colunas_normalizadas.split(",")
        ]

        if "*" not in colunas_lista:
            colunas_ausentes = [
                coluna
                for coluna in (
                    coluna_ordenacao_normalizada,
                    coluna_cursor_normalizada,
                )
                if coluna not in colunas_lista
            ]

            if colunas_ausentes:
                raise ValueError(
                    "A seleção de colunas deve incluir as colunas "
                    f"'{coluna_ordenacao_normalizada}' e "
                    f"'{coluna_cursor_normalizada}'."
                )

    if (
        isinstance(limite, bool)
        or not isinstance(limite, int)
        or limite <= 0
        or limite > LIMITE_MAXIMO_PAGINACAO
    ):
        logger.error(
            "Tentativa de consulta paginada com limite inválido limite=%s",
            limite,
        )
        raise ValueError(
            f"O limite da consulta paginada deve ser um inteiro entre "
            f"1 e {LIMITE_MAXIMO_PAGINACAO}."
        )

    # Validação do cursor composto.
    if cursor is not None:
        if not isinstance(cursor, dict):
            raise ValueError(
                "O cursor deve ser um dicionário contendo a data e o identificador."
            )

        if (
            coluna_ordenacao_normalizada not in cursor
            or coluna_cursor_normalizada not in cursor
        ):
            raise ValueError(
                "O cursor deve conter as chaves "
                f"'{coluna_ordenacao_normalizada}' e "
                f"'{coluna_cursor_normalizada}'."
            )

        valor_data_cursor = cursor[coluna_ordenacao_normalizada]
        valor_id_cursor = cursor[coluna_cursor_normalizada]

        data_cursor_normalizada = _normalizar_data_cursor(valor_data_cursor)

        if (
            isinstance(valor_id_cursor, bool)
            or not isinstance(valor_id_cursor, int)
            or valor_id_cursor <= 0
        ):
            raise ValueError(
                "O identificador presente no cursor deve ser um inteiro maior que zero."
            )

    if filtros_in is not None:
        for coluna, valores in filtros_in.items():
            if (
                isinstance(valores, (str, bytes))
                or not isinstance(valores, Sequence)
                or len(valores) == 0
            ):
                logger.error(
                    "Tentativa de consulta paginada com filtros_in inválido coluna=%s",
                    coluna,
                )
                raise ValueError(
                    f"Os valores de 'filtros_in' para '{coluna}' "
                    "devem ser uma sequência não vazia."
                )

    db = cliente or criar_cliente_supabase()

    try:
        query = db.table(tabela).select(colunas_normalizadas)

        # Filtros de igualdade.
        if filtros:
            for coluna, valor in filtros.items():
                query = query.eq(coluna, valor)

        # Filtros de inclusão.
        if filtros_in:
            for coluna, valores in filtros_in.items():
                query = query.in_(coluna, list(valores))

        # Filtros por intervalo de datas.
        if coluna_data:
            if data_inicio is not None:
                query = query.gte(coluna_data, str(data_inicio))

            if data_fim is not None:
                query = query.lte(coluna_data, str(data_fim))

        # Paginação por cursor composto.
        if cursor is not None:
            data_cursor = data_cursor_normalizada
            id_cursor = cursor[coluna_cursor_normalizada]

            condicao_cursor = (
                f"{coluna_ordenacao_normalizada}.lt.{data_cursor},"
                f"and("
                f"{coluna_ordenacao_normalizada}.eq.{data_cursor},"
                f"{coluna_cursor_normalizada}.lt.{id_cursor}"
                f")"
            )

            query = query.lte(coluna_ordenacao_normalizada, data_cursor).or_(condicao_cursor)

        # Ordenação executada pelo PostgreSQL.
        query = (
            query
            .order(coluna_ordenacao_normalizada, desc=True)
            .order(coluna_cursor_normalizada, desc=True)
            .limit(limite + 1)
        )

        resposta = query.execute()
        dados = resposta.data or []

    except Exception as e:
        logger.error(
            "Erro na operação de consulta paginada tabela=%s erro=%s",
            tabela,
            e,
        )
        raise ErroOperacaoBanco(
            "consulta_paginada",
            tabela,
            detalhe=str(e),
        ) from e

    # Verifica se existe uma próxima página.
    has_next = len(dados) > limite

    # Remove o registro adicional utilizado para identificar has_next.
    items = dados[:limite]

    next_cursor = None

    if has_next and items:
        ultimo_registro = items[-1]

        if (
            coluna_ordenacao_normalizada not in ultimo_registro
            or coluna_cursor_normalizada not in ultimo_registro
        ):
            logger.error(
                "Colunas do cursor não retornadas pela consulta tabela=%s",
                tabela,
            )
            raise ErroOperacaoBanco(
                "consulta_paginada",
                tabela,
                detalhe=(
                    "As colunas necessárias para montar o cursor "
                    "não foram retornadas pela consulta."
                ),
            )

        next_cursor = {
            coluna_ordenacao_normalizada: ultimo_registro[
                coluna_ordenacao_normalizada
            ],
            coluna_cursor_normalizada: ultimo_registro[
                coluna_cursor_normalizada
            ],
        }

    logger.info(
        "Consulta paginada concluída tabela=%s registros_retornados=%s "
        "has_next=%s next_cursor=%s",
        tabela,
        len(items),
        has_next,
        next_cursor,
    )

    return {
        "items": items,
        "pagination": {
            "limit": limite,
            "next_cursor": next_cursor,
            "has_next": has_next,
        },
    }


def inserir_registros(
    tabela: str,
    dados: Union[Dict[str, Any], List[Dict[str, Any]]],
    cliente: Optional[Client] = None,
) -> List[Dict[str, Any]]:
    """
    Realiza inserção (INSERT) de um ou mais registros em uma tabela do banco.

    Args:
        tabela (str): Nome da tabela onde os dados serão inseridos.
        dados (Union[Dict[str, Any], List[Dict[str, Any]]]): Dicionário (para um
            único registro) ou lista de dicionários (para inserção em lote).
        cliente (Optional[Client]): Instância opcional do cliente Supabase.

    Returns:
        List[Dict[str, Any]]: Lista contendo os registros recém-inseridos no banco.

    Raises:
        ValueError: Se o nome da tabela for vazio ou se 'dados' estiver vazio.
        ErroOperacaoBanco: Se ocorrer falha de integridade, constraint ou comunicação
            ao inserir os registros no Supabase.
    """
    if not tabela or not tabela.strip():
        logger.error("Tentativa de inserção com nome de tabela vazio")
        raise ValueError("O nome da tabela não pode ser vazio.")

    if not dados:
        logger.error("Tentativa de inserção com payload vazio tabela=%s", tabela)
        raise ValueError("Os dados para inserção não podem ser vazios.")

    db = cliente or criar_cliente_supabase()

    try:
        resposta = db.table(tabela).insert(dados).execute()
        inseridos = resposta.data or []
        logger.info(
            "Inserção concluída tabela=%s registros_inseridos=%s",
            tabela,
            len(inseridos),
        )
        return inseridos
    except Exception as e:
        logger.error(
            "Erro na operação de inserção tabela=%s erro=%s",
            tabela,
            e,
        )
        raise ErroOperacaoBanco("insercao", tabela, detalhe=str(e)) from e


def atualizar_registro(
    tabela: str,
    id_registro: int,
    novos_dados: Dict[str, Any],
    coluna_id: str = "id",
    cliente: Optional[Client] = None,
) -> List[Dict[str, Any]]:
    """
    Realiza atualização (UPDATE) de um registro específico pelo seu identificador.

    Args:
        tabela (str): Nome da tabela onde o registro será atualizado.
        id_registro (int): Identificador único (ID) do registro a ser modificado.
        novos_dados (Dict[str, Any]): Dicionário contendo as colunas e os novos
            valores a serem atualizados.
        coluna_id (str): Nome da coluna chave primária usada no filtro (padrão 'id').
        cliente (Optional[Client]): Instância opcional do cliente Supabase.

    Returns:
        List[Dict[str, Any]]: Lista contendo o registro atualizado retornado pelo banco.

    Raises:
        ValueError: Se o nome da tabela for vazio ou se 'novos_dados' estiver vazio.
        ErroOperacaoBanco: Se ocorrer falha durante a atualização no Supabase.
    """
    if not tabela or not tabela.strip():
        logger.error("Tentativa de atualização com nome de tabela vazio")
        raise ValueError("O nome da tabela não pode ser vazio.")

    if not novos_dados:
        logger.error("Tentativa de atualização sem novos dados tabela=%s", tabela)
        raise ValueError("Os dados para atualização não podem ser vazios.")

    db = cliente or criar_cliente_supabase()

    try:
        resposta = (
            db.table(tabela)
            .update(novos_dados)
            .eq(coluna_id, id_registro)
            .execute()
        )
        atualizados = resposta.data or []
        logger.info(
            "Atualização concluída tabela=%s id=%s registros_afetados=%s",
            tabela,
            id_registro,
            len(atualizados),
        )
        return atualizados
    except Exception as e:
        logger.error(
            "Erro na operação de atualização tabela=%s id=%s erro=%s",
            tabela,
            id_registro,
            e,
        )
        raise ErroOperacaoBanco("atualizacao", tabela, detalhe=str(e)) from e


def excluir_arquivo(id_arquivo:int, cliente: Optional[Client] = None) -> list[Dict[str,Any]]:
    """
    Exclui um registro da tabela 'informacoes_arquivo' a partir do seu ID.

    A exclusão é idempotente: caso nenhum registro seja encontrado para o ID
    informado, retorna uma lista vazia sem lançar exceção. Quando o registro
    existe, todas as ocorrências vinculadas em 'ocorrencias_crimes' também são
    removidas automaticamente pelo banco (ON DELETE CASCADE).

    Args:
        id_arquivo (int): Identificador único do arquivo a ser excluído
            (deve ser um número inteiro maior que zero).
        cliente (Optional[Client]): Instância opcional do cliente Supabase.
            Caso omitido, um novo cliente será instanciado automaticamente.

    Returns:
        List[Dict[str, Any]]: Lista contendo o registro excluído ou lista
            vazia caso o ID não exista na tabela.

    Raises:
        ValueError: Se 'id_arquivo' não for um inteiro válido ou for menor
            ou igual a zero.
        ErroOperacaoBanco: Se ocorrer falha de integridade, permissão ou
            comunicação ao excluir o registro no Supabase.
    """
    if isinstance(id_arquivo, bool) or not isinstance(id_arquivo, int) or id_arquivo <= 0:
        logger.error("id_arquivo inválido")
        raise ValueError("O id_arquivo deve ser um inteiro maior que 0")
    db = cliente or criar_cliente_supabase()
    try:
        resposta = db.table("informacoes_arquivo").delete().eq("id", id_arquivo).execute()
        removidos = resposta.data or []
        if not removidos:
            logger.warning("Nenhum registro encontrado para o id=%s",id_arquivo)
        else:
            logger.info("O registro de id=%s foi removido CASCADE removeu ocorrências associadas", id_arquivo)
        return removidos
    except Exception as e:
        logger.error(
            "Erro na operação de exclusão tabela=informacoes_arquivo id=%s erro=%s",
            id_arquivo,
            e,
        )
        raise ErroOperacaoBanco("exclusao", "informacoes_arquivo", detalhe=str(e)) from e


def contar_ocorrencias_por_arquivo(arquivo_id:int, cliente: Optional[Client] = None) -> int:
    """
    Conta o número de ocorrências vinculadas a um arquivo específico na tabela 'ocorrencias_crimes'.

    Args:
        arquivo_id (int): Identificador único do arquivo para o qual as ocorrências serão contadas.
        cliente (Optional[Client]): Instância opcional do cliente Supabase.
            Caso omitido, um novo cliente será instanciado automaticamente.

    Returns:
        int: Número de ocorrências associadas ao arquivo especificado.

    Raises:
        ValueError: Se 'arquivo_id' não for um inteiro válido ou for menor
            ou igual a zero.
        ErroOperacaoBanco: Se ocorrer falha de comunicação ou consulta ao Supabase.
    """
    if isinstance(arquivo_id, bool) or not isinstance(arquivo_id, int) or arquivo_id <= 0:
        logger.error("arquivo_id inválido para contagem")
        raise ValueError("O arquivo_id deve ser um inteiro maior que 0")
    
    db = cliente or criar_cliente_supabase()
    try:
        resposta = (
            db.table("ocorrencias_crimes")
            .select("id", count="exact", head=True)
            .eq("arquivo_id", arquivo_id)
            .execute()
        )
    except Exception as e:
        logger.error(
            "Erro na operação de contagem tabela=ocorrencias_crimes arquivo_id=%s erro=%s",
            arquivo_id,
            e,
        )
        raise ErroOperacaoBanco("contagem", "ocorrencias_crimes", detalhe=str(e)) from e

    if resposta.count is None:
        logger.error("Contagem retornou None para arquivo_id=%s", arquivo_id)
        raise ErroOperacaoBanco(
            "contagem",
            "ocorrencias_crimes",
            "O banco não retornou a contagem de registros.",
        )

    total = int(resposta.count)
    logger.info("Contagem de ocorrências para arquivo_id=%s: %s", arquivo_id, total)
    return total