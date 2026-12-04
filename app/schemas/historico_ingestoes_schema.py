from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class CursorHistoricoSchema(BaseModel):
    """Cursor composto do histórico (`ORDER BY criado_em DESC, id DESC`)."""
    criado_em: datetime
    id: int


class PaginationMetaHistorico(BaseModel):
    """Metadados de paginação de `/historico-ingestoes/` (independente dos de crimes)."""
    limit: int
    next_cursor: Optional[CursorHistoricoSchema] = None
    has_next: bool


class HistoricoIngestaoResponse(BaseModel):
    id: int
    data_inicio: datetime
    data_fim: Optional[datetime] = None
    status: str
    qtd_arquivos_encontrados: int
    qtd_arquivos_processados: int
    qtd_arquivos_falhas: int
    mensagem_erro: Optional[str] = None
    criado_em: datetime


class HistoricoIngestaoPaginadoResponse(BaseModel):
    items: List[HistoricoIngestaoResponse]
    pagination: PaginationMetaHistorico
