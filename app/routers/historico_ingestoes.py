from datetime import date, datetime
from typing import Annotated, Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Query

from app.schemas.historico_ingestoes_schema import HistoricoIngestaoPaginadoResponse
from app.services.historico_ingestoes_service import HistoricoIngestoesService
from database.repository import LIMITE_MAXIMO_PAGINACAO, LIMITE_PADRAO_PAGINACAO

router = APIRouter(prefix="/historico-ingestoes", tags=["Histórico de Ingestões"])

# ---- Documentação OpenAPI das respostas de erro ----
_EXEMPLO_422_STATUS: Dict[str, Any] = {
    "detail": "Status inválido 'INVALIDO'. Valores permitidos: EM_ANDAMENTO, FALHA, PARCIAL, SUCESSO."
}


def _respostas(detalhe_404: str, exemplo_422: Dict[str, Any] = _EXEMPLO_422_STATUS) -> Dict[int, Dict[str, Any]]:
    """Monta o bloco `responses` do OpenAPI com os erros possíveis da rota."""
    return {
        404: {
            "description": "Nenhum dado encontrado",
            "content": {"application/json": {"example": {"detail": detalhe_404}}},
        },
        422: {
            "description": "Erro de validação nos parâmetros de consulta",
            "content": {"application/json": {"example": exemplo_422}},
        },
        500: {
            "description": "Erro interno (consulta ao banco ou configuração)",
            "content": {
                "application/json": {
                    "example": {
                        "erro": "Erro na Operação do Banco",
                        "mensagem": "Falha ao executar a operação solicitada no Supabase.",
                    }
                }
            },
        },
        503: {
            "description": "Banco de dados indisponível",
            "content": {
                "application/json": {
                    "example": {
                        "erro": "Erro de Conexão com o Banco",
                        "mensagem": "Não foi possível estabelecer comunicação com o Supabase.",
                    }
                }
            },
        },
    }


# Tipos anotados reutilizáveis (mesmo padrão de app/routers/crimes.py)
LimitParam = Annotated[
    int,
    Query(
        gt=0,
        le=LIMITE_MAXIMO_PAGINACAO,
        description=(
            f"Número máximo de registros por página "
            f"(padrão: {LIMITE_PADRAO_PAGINACAO}, máx.: {LIMITE_MAXIMO_PAGINACAO})"
        ),
    ),
]

CursorCriadoEmParam = Annotated[
    Optional[datetime],
    Query(
        description=(
            "Componente temporal do cursor: `next_cursor.criado_em` da página anterior "
            "(ISO 8601, ex.: 2026-11-27T11:42:22.453124Z). Deve ser enviado junto com `cursor_id`."
        ),
    ),
]

CursorIdParam = Annotated[
    Optional[int],
    Query(
        gt=0,
        description=(
            "Componente de desempate do cursor: `next_cursor.id` da página anterior. "
            "Deve ser enviado junto com `cursor_criado_em`."
        ),
    ),
]


@router.get(
    "/",
    response_model=HistoricoIngestaoPaginadoResponse,
    summary="Listar histórico de ingestões",
    description=(
        "Consulta os registros de execuções da tabela `historico_ingestoes` com paginação por cursor "
        "composto (`ORDER BY criado_em DESC, id DESC`). Permite filtrar por status e por data de criação "
        "(`criado_em`). Para a próxima página, envie `cursor_criado_em` e `cursor_id` com os valores de `next_cursor`."
    ),
    responses=_respostas("Nenhum registro de histórico de ingestão encontrado com os filtros fornecidos."),
)
def listar_historico_ingestoes(
    status: Optional[str] = Query(
        None,
        description="Filtrar por status da ingestão: EM_ANDAMENTO, SUCESSO, PARCIAL ou FALHA",
    ),
    data: Optional[date] = Query(
        None,
        description="Filtrar pela data de criação (`criado_em`, dia inteiro em UTC) no formato AAAA-MM-DD",
    ),
    cursor_criado_em: CursorCriadoEmParam = None,
    cursor_id: CursorIdParam = None,
    limit: LimitParam = LIMITE_PADRAO_PAGINACAO,
):
    """Lista as execuções da ingestão, da mais recente para a mais antiga (`criado_em DESC, id DESC`)."""
    try:
        # O service valida o envio conjunto de cursor_criado_em e cursor_id.
        pagina = HistoricoIngestoesService.listar_historico(
            status=status,
            data=data,
            cursor_criado_em=cursor_criado_em,
            cursor_id=cursor_id,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if not pagina["items"]:
        raise HTTPException(
            status_code=404,
            detail="Nenhum registro de histórico de ingestão encontrado com os filtros fornecidos.",
        )
    return pagina
