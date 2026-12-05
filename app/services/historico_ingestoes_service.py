from datetime import date, datetime, time, timezone
from typing import Any, Dict, Optional, Union

from database.repository import LIMITE_PADRAO_PAGINACAO, consultar_registros_paginados

TABELA_HISTORICO_INGESTOES = "historico_ingestoes"
COLUNA_DATA_CRIADO_EM = "criado_em"
STATUS_VALIDOS = {"EM_ANDAMENTO", "SUCESSO", "PARCIAL", "FALHA"}


def _parse_data_br_ou_iso(valor: Optional[str]) -> Optional[date]:
    """
    Converte uma string de data no formato brasileiro (DD/MM/AAAA) ou ISO (AAAA-MM-DD)
    para `datetime.date`. Lança `ValueError` se o formato for inválido.
    """
    if not valor:
        return None

    texto = valor.strip()
    for formato in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            continue

    raise ValueError(
        f"Data inválida '{valor}'. Utilize o formato DD/MM/AAAA (ex.: 21/11/2026)."
    )


def _montar_cursor(
    cursor_criado_em: Optional[datetime], cursor_id: Optional[int]
) -> Optional[Dict[str, Any]]:
    """
    Monta o cursor composto esperado por `consultar_registros_paginados`
    (`{"criado_em": <ISO 8601>, "id": <int>}`).

    Retorna `None` na primeira página (nenhum componente informado) e lança
    `ValueError` se só um dos dois for informado ou se `cursor_id <= 0`.
    """
    if cursor_criado_em is None and cursor_id is None:
        return None
    if cursor_criado_em is None or cursor_id is None:
        raise ValueError(
            "Os parâmetros 'cursor_criado_em' e 'cursor_id' devem ser informados juntos."
        )
    if cursor_id <= 0:
        raise ValueError("O parâmetro 'cursor_id' deve ser um inteiro positivo.")
    return {COLUNA_DATA_CRIADO_EM: cursor_criado_em.isoformat(), "id": cursor_id}


class HistoricoIngestoesService:
    @staticmethod
    def listar_historico(
        status: Optional[str] = None,
        data: Optional[Union[date, str]] = None,
        cursor_criado_em: Optional[datetime] = None,
        cursor_id: Optional[int] = None,
        limit: Optional[int] = None,
    ) -> Dict[str, Any]:
        filtros: Dict[str, Any] = {}

        # ---- validação de status ----
        if status:
            status_normalizado = " ".join(status.split()).upper()
            if status_normalizado not in STATUS_VALIDOS:
                raise ValueError(
                    f"Status inválido '{status}'. "
                    f"Valores permitidos: {', '.join(sorted(STATUS_VALIDOS))}."
                )
            filtros["status"] = status_normalizado

        # ---- validação de limit e cursor ----
        limite_efetivo = LIMITE_PADRAO_PAGINACAO if limit is None else limit
        if limite_efetivo <= 0:
            raise ValueError("O parâmetro 'limit' deve ser um inteiro positivo.")
        cursor = _montar_cursor(cursor_criado_em, cursor_id)

        # ---- normalização da data (aceita date ou string BR/ISO) ----
        data_normalizada: Optional[date]
        if isinstance(data, str):
            data_normalizada = _parse_data_br_ou_iso(data)
        else:
            data_normalizada = data

        data_inicio: Optional[str] = None
        data_fim: Optional[str] = None
        if data_normalizada is not None:
            data_inicio = datetime.combine(
                data_normalizada, time.min, tzinfo=timezone.utc
            ).isoformat()
            data_fim = datetime.combine(
                data_normalizada, time.max, tzinfo=timezone.utc
            ).isoformat()

        # Ordenação: criado_em DESC, id DESC (nunca `data_fato`, que não existe aqui).
        return consultar_registros_paginados(
            tabela=TABELA_HISTORICO_INGESTOES,
            filtros=filtros or None,
            limite=limite_efetivo,
            cursor=cursor,
            coluna_cursor="id",
            coluna_ordenacao=COLUNA_DATA_CRIADO_EM,
            coluna_data=COLUNA_DATA_CRIADO_EM if data_normalizada is not None else None,
            data_inicio=data_inicio,
            data_fim=data_fim,
        )
