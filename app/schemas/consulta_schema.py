from datetime import date, time, datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict


class CursorCrimeSchema(BaseModel):
    """Cursor composto das consultas de crimes (`ORDER BY data_fato DESC, id DESC`)."""
    data_fato: date
    id: int


class PaginationMeta(BaseModel):
    """Metadados de paginação das rotas `/crimes/*`."""
    limit: int
    next_cursor: Optional[CursorCrimeSchema] = None
    has_next: bool


class CrimeGeralResponse(BaseModel):
    """Schema unificado para resposta das rotas de consulta de crimes."""
    id: int
    arquivo_id: Optional[int] = None
    tipo_crime: Optional[str] = None
    municipio: Optional[str] = None
    ais: Optional[str] = None
    local_fato: Optional[str] = None
    data_fato: Optional[date] = None
    hora_fato: Optional[time] = None
    dia_semana: Optional[str] = None
    st_dia_semana_divergente: bool = False
    st_idade_invalida: bool = False
    natureza: Optional[str] = None
    meio_empregado: Optional[str] = None
    vitima_genero: Optional[str] = None
    vitima_idade: Optional[int] = None
    vitima_escolaridade: Optional[str] = None
    vitima_raca: Optional[str] = None
    vitima_orientacao_sexual: Optional[str] = None
    quantidade_armas: Optional[int] = None
    tipo_entorpecente: Optional[str] = None
    peso_entorpecente_kg: Optional[float] = None
    criado_em: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class CrimeGeralPaginadoResponse(BaseModel):
    items: List[CrimeGeralResponse]
    pagination: PaginationMeta
