import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

ROTAS = ("/crimes/", "/crimes/cvli", "/crimes/preconceito", "/crimes/operacionais", "/crimes/vitimas")
ALVO_MOCK = "app.services.crime_service.consultar_registros_paginados"


def _pagina_mock(items, limit=100, next_cursor=None, has_next=False):
    return {
        "items": items,
        "pagination": {
            "limit": limit,
            "next_cursor": next_cursor,
            "has_next": has_next,
        },
    }


def _item_generico(**overrides):
    """Item com todos os campos possíveis; cada schema de resposta usa apenas os seus."""
    base = {
        "id": 1,
        "arquivo_id": 10,
        "tipo_crime": "CRIMES VIOLENTOS LETAIS E INTENCIONAIS - CVLI",
        "ais": "AIS 01",
        "municipio": "Fortaleza",
        "data_fato": "2024-05-10",
        "hora_fato": "21:30:00",
        "dia_semana": "Sexta-feira",
        "st_dia_semana_divergente": False,
        "st_idade_invalida": False,
        "vitima_genero": "Masculino",
        "vitima_idade": 30,
        "vitima_escolaridade": "Ensino Médio",
        "vitima_raca": "Parda",
        "natureza": "Homicídio",
        "meio_empregado": "Arma de fogo",
        "local_fato": "Via Pública",
        "vitima_orientacao_sexual": "Homossexual",
    }
    base.update(overrides)
    return base


def _item_cvli_mock(**overrides):
    return _item_generico(**overrides)


def _item_preconceito_mock(**overrides):
    return _item_generico(id=2, tipo_crime="HOMOFOBIA E TRANSFOBIA", **overrides)


def _item_operacional_mock(**overrides):
    return _item_generico(id=3, tipo_crime="FURTO", ais="AIS 02", **overrides)


def _item_vitima_mock(**overrides):
    return _item_generico(id=4, tipo_crime="CRIMES SEXUAIS", vitima_genero="Feminino", **overrides)


def _capturar(monkeypatch, pagina=None):
    """Substitui o repositório paginado e devolve o dict que acumula os kwargs recebidos."""
    capturado = {"chamadas": 0}

    def fake(**kwargs):
        capturado.update(kwargs)
        capturado["chamadas"] += 1
        return pagina if pagina is not None else _pagina_mock([_item_generico()])

    monkeypatch.setattr(ALVO_MOCK, fake)
    return capturado


# ---------------------------------------------------------------------------
# Primeira página e cursor composto
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("rota", ROTAS)
def test_primeira_pagina_sem_cursor(monkeypatch, rota):
    capturado = _capturar(monkeypatch)

    response = client.get(rota)

    assert response.status_code == 200
    assert capturado["cursor"] is None
    assert capturado["coluna_ordenacao"] == "data_fato"
    assert capturado["coluna_cursor"] == "id"
    assert capturado["limite"] == 100
    dados = response.json()
    assert "items" in dados and "pagination" in dados


@pytest.mark.parametrize("rota", ROTAS)
def test_proxima_pagina_com_cursor_composto(monkeypatch, rota):
    capturado = _capturar(monkeypatch)

    response = client.get(
        rota,
        params={"limit": 10, "cursor_data_fato": "2026-08-20", "cursor_id": 103},
    )

    assert response.status_code == 200
    assert capturado["cursor"] == {"data_fato": "2026-08-20", "id": 103}
    assert capturado["limite"] == 10
    assert capturado["coluna_ordenacao"] == "data_fato"


@pytest.mark.parametrize("rota", ROTAS)
def test_cursor_data_fato_sem_cursor_id_retorna_422(monkeypatch, rota):
    capturado = _capturar(monkeypatch)

    response = client.get(rota, params={"cursor_data_fato": "2026-08-20"})

    assert response.status_code == 422
    assert "devem ser informados juntos" in response.json()["detail"]
    assert capturado["chamadas"] == 0


@pytest.mark.parametrize("rota", ROTAS)
def test_cursor_id_sem_cursor_data_fato_retorna_422(monkeypatch, rota):
    capturado = _capturar(monkeypatch)

    response = client.get(rota, params={"cursor_id": 103})

    assert response.status_code == 422
    assert "devem ser informados juntos" in response.json()["detail"]
    assert capturado["chamadas"] == 0


@pytest.mark.parametrize("rota", ROTAS)
@pytest.mark.parametrize(
    "params",
    [
        {"cursor_data_fato": "2026-08-20", "cursor_id": 0},
        {"cursor_data_fato": "2026-08-20", "cursor_id": -5},
        {"cursor_data_fato": "2026-08-20", "cursor_id": "abc"},
        {"cursor_data_fato": "data-invalida", "cursor_id": 10},
    ],
)
def test_cursor_com_valores_invalidos_retorna_422(monkeypatch, rota, params):
    capturado = _capturar(monkeypatch)

    response = client.get(rota, params=params)

    assert response.status_code == 422
    assert capturado["chamadas"] == 0


def test_cursor_antigo_inteiro_nao_e_mais_usado_como_cursor(monkeypatch):
    """O parâmetro antigo `cursor` é ignorado: a consulta é tratada como primeira página."""
    capturado = _capturar(monkeypatch)

    response = client.get("/crimes/cvli?cursor=100")

    assert response.status_code == 200
    assert capturado["cursor"] is None


# ---------------------------------------------------------------------------
# next_cursor e fim da paginação
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("rota", ROTAS)
def test_retorna_next_cursor_composto(monkeypatch, rota):
    pagina = _pagina_mock(
        [_item_generico()],
        limit=1,
        next_cursor={"data_fato": "2024-05-10", "id": 1},
        has_next=True,
    )
    _capturar(monkeypatch, pagina)

    response = client.get(rota, params={"limit": 1})

    assert response.status_code == 200
    assert response.json()["pagination"] == {
        "limit": 1,
        "next_cursor": {"data_fato": "2024-05-10", "id": 1},
        "has_next": True,
    }


def test_ultima_pagina_tem_next_cursor_nulo(monkeypatch):
    pagina = _pagina_mock([_item_generico()], limit=10, next_cursor=None, has_next=False)
    _capturar(monkeypatch, pagina)

    response = client.get(
        "/crimes/", params={"limit": 10, "cursor_data_fato": "2020-01-01", "cursor_id": 5}
    )

    assert response.status_code == 200
    assert response.json()["pagination"]["has_next"] is False
    assert response.json()["pagination"]["next_cursor"] is None


@pytest.mark.parametrize("rota", ROTAS)
def test_sem_registros_retorna_404(monkeypatch, rota):
    _capturar(monkeypatch, _pagina_mock([]))

    assert client.get(rota).status_code == 404


def test_cursor_alem_da_ultima_pagina_retorna_404(monkeypatch):
    _capturar(monkeypatch, _pagina_mock([]))

    response = client.get(
        "/crimes/", params={"cursor_data_fato": "2000-01-01", "cursor_id": 1}
    )

    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Filtros continuam funcionando com a nova paginação
# ---------------------------------------------------------------------------
def test_filtros_gerais_combinados_com_cursor(monkeypatch):
    capturado = _capturar(monkeypatch)

    response = client.get(
        "/crimes/",
        params={
            "municipio": "fortaleza",
            "tipo_crime": "furto",
            "data_inicio": "2025-01-01",
            "data_fim": "2025-03-31",
            "cursor_data_fato": "2025-03-15",
            "cursor_id": 77,
            "limit": 20,
        },
    )

    assert response.status_code == 200
    assert capturado["filtros"] == {"municipio": "Fortaleza", "tipo_crime": "FURTO"}
    assert capturado["coluna_data"] == "data_fato"
    assert str(capturado["data_inicio"]) == "2025-01-01"
    assert str(capturado["data_fim"]) == "2025-03-31"
    assert capturado["cursor"] == {"data_fato": "2025-03-15", "id": 77}
    assert capturado["limite"] == 20


def test_listar_cvli_com_filtros_especificos(monkeypatch):
    capturado = _capturar(monkeypatch)

    response = client.get(
        "/crimes/cvli",
        params={
            "municipio": "Fortaleza",
            "ais": "AIS 01",
            "dia_semana": "Segunda-feira",
            "natureza": "Homicídio",
            "meio_empregado": "Arma de fogo",
            "vitima_genero": "Masculino",
            "vitima_raca": "Parda",
            "vitima_idade": 25,
            "vitima_escolaridade": "Ensino Médio",
            "data_inicio": "2024-01-01",
            "data_fim": "2024-12-31",
            "cursor_data_fato": "2024-06-01",
            "cursor_id": 9,
            "limit": 5,
        },
    )

    assert response.status_code == 200
    assert capturado["filtros"]["tipo_crime"] == "CRIMES VIOLENTOS LETAIS E INTENCIONAIS - CVLI"
    assert capturado["filtros"]["vitima_idade"] == 25
    assert capturado["cursor"] == {"data_fato": "2024-06-01", "id": 9}
    assert isinstance(response.json()["items"], list)


def test_listar_preconceito_com_filtros_especificos(monkeypatch):
    capturado = _capturar(monkeypatch, _pagina_mock([_item_preconceito_mock()]))

    response = client.get(
        "/crimes/preconceito",
        params={
            "municipio": "Fortaleza",
            "local_fato": "Via Pública",
            "vitima_orientacao_sexual": "Homossexual",
            "vitima_idade": 30,
            "data_inicio": "2024-01-01",
            "data_fim": "2024-12-31",
            "cursor_data_fato": "2024-05-10",
            "cursor_id": 2,
        },
    )

    assert response.status_code == 200
    assert capturado["filtros"]["tipo_crime"] == "HOMOFOBIA E TRANSFOBIA"
    assert capturado["cursor"] == {"data_fato": "2024-05-10", "id": 2}


def test_listar_operacionais_envia_filtro_in_e_cursor(monkeypatch):
    capturado = _capturar(monkeypatch, _pagina_mock([_item_operacional_mock()], limit=5))

    response = client.get(
        "/crimes/operacionais",
        params={
            "municipio": "Fortaleza",
            "ais": "AIS 02",
            "dia_semana": "Sexta-feira",
            "cursor_data_fato": "2024-05-10",
            "cursor_id": 3,
            "limit": 5,
        },
    )

    assert response.status_code == 200
    assert capturado["filtros_in"] == {
        "tipo_crime": ["FURTO", "CRIMES VIOLENTOS CONTRA O PATRIMÔNIO - CVP"]
    }
    assert capturado["cursor"] == {"data_fato": "2024-05-10", "id": 3}


def test_listar_vitimas_envia_filtro_in_e_cursor(monkeypatch):
    capturado = _capturar(monkeypatch, _pagina_mock([_item_vitima_mock()], limit=5))

    response = client.get(
        "/crimes/vitimas",
        params={
            "municipio": "Fortaleza",
            "vitima_genero": "Feminino",
            "vitima_raca": "Parda",
            "vitima_idade": 28,
            "vitima_escolaridade": "Superior",
            "cursor_data_fato": "2024-05-10",
            "cursor_id": 4,
            "limit": 5,
        },
    )

    assert response.status_code == 200
    assert len(capturado["filtros_in"]["tipo_crime"]) == 3
    assert capturado["cursor"] == {"data_fato": "2024-05-10", "id": 4}


# ---------------------------------------------------------------------------
# Validações que não dependem da paginação (preservadas)
# ---------------------------------------------------------------------------
def test_listar_cvli_com_limite_negativo():
    response = client.get("/crimes/cvli?limit=-10")
    assert response.status_code == 422
    assert any(err["type"] == "greater_than" for err in response.json()["detail"])


def test_listar_cvli_com_limite_invalido_texto():
    response = client.get("/crimes/cvli?limit=abc")
    assert response.status_code == 422
    assert any(err["type"] == "int_parsing" for err in response.json()["detail"])


def test_listar_cvli_com_limite_acima_do_maximo():
    assert client.get("/crimes/cvli?limit=501").status_code == 422


def test_listar_crimes_intervalo_datas_invalido():
    response = client.get("/crimes/?data_inicio=2026-12-31&data_fim=2026-01-01")
    assert response.status_code == 422


def test_rotas_especificas_intervalo_datas_invalido():
    for rota in ROTAS[1:]:
        response = client.get(f"{rota}?data_inicio=2026-12-31&data_fim=2026-01-01")
        assert response.status_code == 422


def test_rotas_especificas_idade_negativa_invalida():
    for rota in ("/crimes/cvli", "/crimes/preconceito", "/crimes/vitimas"):
        response = client.get(f"{rota}?vitima_idade=-1")
        assert response.status_code == 422


def test_listar_cvli_idade_nao_informada_vira_null(monkeypatch):
    _capturar(monkeypatch, _pagina_mock([_item_cvli_mock(vitima_idade="Não Informada")], limit=1))

    response = client.get("/crimes/cvli", params={"limit": 1})

    assert response.status_code == 200
    assert response.json()["items"][0]["vitima_idade"] is None
