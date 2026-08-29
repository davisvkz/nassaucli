"""`screenparams.contexto_curso`: descoberta de parâmetros por aluno na home,
com override por flag e cache por conta. Desde o passo 13 da migração, o
cache é um dict injetado pelo chamador (antes, `_cache` era um global de
módulo) — cada teste usa o seu próprio, sem vazar entre eles."""

import pytest

from nassaucli import screenparams
from tests.conftest import FakeClient, FakeResponse

HOME_COM_PARAMS = (
    "CursoEdicao=123&PeriodoLetivo=2026.1&CodColigada=7"
    "&IDHABILITACAOFILIAL=9&IDPERLET=42"
)


def test_contexto_curso_discovers_all_params_from_home():
    client = FakeClient(transcript=[FakeResponse(text=HOME_COM_PARAMS)])
    resultado = screenparams.contexto_curso(client, {}, cache={})
    assert resultado == {
        "curso_edicao": "123",
        "periodo": "2026.1",
        "coligada": "7",
        "idhabilitacaofilial": "9",
        "idperlet": "42",
    }


def test_contexto_curso_flag_override_skips_the_home_fetch_for_all_params():
    client = FakeClient()  # sem rotas: qualquer GET levantaria AssertionError
    resultado = screenparams.contexto_curso(
        client,
        {
            "curso_edicao": "1",
            "periodo": "2026.1",
            "coligada": "1",
            "idhabilitacaofilial": "1",
            "idperlet": "1",
        },
        cache={},
    )
    assert resultado["curso_edicao"] == "1"
    assert client.calls == []


def test_contexto_curso_flag_override_wins_over_discovered_value():
    client = FakeClient(transcript=[FakeResponse(text=HOME_COM_PARAMS)])
    resultado = screenparams.contexto_curso(client, {"curso_edicao": "999"}, cache={})
    assert resultado["curso_edicao"] == "999"
    assert resultado["periodo"] == "2026.1"  # os outros vêm da home


def test_contexto_curso_raises_paramerror_with_flag_hint_when_missing():
    client = FakeClient(transcript=[FakeResponse(text="<html>sem nada</html>")])
    with pytest.raises(screenparams.ParamError) as exc_info:
        screenparams.contexto_curso(client, {}, cache={})
    assert "--curso-edicao" in str(exc_info.value)


def test_contexto_curso_caches_by_account_a_single_home_fetch():
    client = FakeClient(transcript=[FakeResponse(text=HOME_COM_PARAMS)])
    client.account = "alice"
    cache = {}
    screenparams.contexto_curso(client, {}, cache=cache)
    screenparams.contexto_curso(client, {}, cache=cache)  # 2ª chamada: usa o cache
    assert len(client.calls) == 1
    assert "alice" in cache


def test_resolver_returns_contexto_curso():
    assert screenparams.resolver("contexto_curso") is screenparams.contexto_curso


def test_resolver_raises_for_unknown_name():
    with pytest.raises(screenparams.ParamError):
        screenparams.resolver("desconhecido")
