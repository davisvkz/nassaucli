"""`ava.AVA`: `api_get` (retry com re-prime), `has_ava_cookie`,
`trocar_disciplina` — usando um `Portal`-símile mínimo com `.raw_session`
falsificado (o mesmo acessor público que `Portal.raw_session` delega e que o
código de produção usa)."""

import pytest
import tenacity

from nassaucli import ava
from nassaucli import disciplinas as disc_mod
from nassaucli.infra.http import sso
from tests.conftest import FakeSession


class _FakeAvaClient:
    """Só o suficiente de `infra.http.client.Client` para os testes de AVA:
    `host`/`raw_session` — os acessores públicos que `ava.py` usa."""

    def __init__(self, session, host=ava.AVA_HOST):
        self.host = host
        self.raw_session = session

    def get_cookies(self):
        return []


class _FakePortal:
    def __init__(self, session):
        self.account = None
        self.client = _FakeAvaClient(session)

    @property
    def raw_session(self):
        return self.client.raw_session


@pytest.fixture(autouse=True)
def _no_real_sso(monkeypatch):
    monkeypatch.setattr(sso, "establish", lambda s: None)


def test_has_ava_cookie_true_when_ubiqua_present():
    session = FakeSession(cookies=[{"name": "ubiqua-access-token", "value": "x"}])
    a = ava.AVA(_FakePortal(session))
    assert a.has_ava_cookie() is True


def test_has_ava_cookie_false_when_absent():
    session = FakeSession(cookies=[{"name": "other", "value": "x"}])
    a = ava.AVA(_FakePortal(session))
    assert a.has_ava_cookie() is False


_SSO_URL = f"https://{ava.AVA_HOST}{ava.AVA_SSO_PATH}"


def test_api_get_returns_result_on_first_ok(monkeypatch):
    session = FakeSession(
        routes={
            _SSO_URL: _Resp("ok"),
            ava.CONTENT_BASE + "/discipline": _Resp('{"status":"OK","result":{"a":1}}'),
        }
    )
    a = ava.AVA(_FakePortal(session))
    assert a.discipline() == {"a": 1}
    assert a.primes == 1  # um prime só, no primeiro attempt


def test_api_get_retries_and_reprimes_on_non_ok_json():
    """A 1ª resposta não é OK -> re-prime (attempt>0) -> 2ª resposta OK.

    `wait=tenacity.wait_none()` substitui o antigo `monkeypatch.setattr(
    ava.time, "sleep", ...)`: o backoff agora é gerenciado pelo `tenacity`
    (`tenacity.nap.sleep`), não mais por uma chamada direta a `time.sleep`
    dentro de `ava.py` — não há mais um `ava.time` pra patchar."""
    session = FakeSession(
        routes={
            _SSO_URL: _Resp("ok"),
            ava.CONTENT_BASE + "/discipline": [
                _Resp('{"status":"FAIL"}'),
                _Resp('{"status":"OK","result":{"a":1}}'),
            ],
        }
    )
    a = ava.AVA(_FakePortal(session))
    assert a.api_get("/discipline", wait=tenacity.wait_none()) == {
        "status": "OK", "result": {"a": 1},
    }
    assert a.primes == 2  # um prime por attempt: 2 attempts


def test_api_get_raises_avaerror_after_exhausting_retries():
    session = FakeSession(
        routes={
            _SSO_URL: _Resp("ok"),
            ava.CONTENT_BASE + "/discipline": [_Resp('{"status":"FAIL"}')] * 4,
        }
    )
    a = ava.AVA(_FakePortal(session))
    with pytest.raises(ava.AVAError):
        a.api_get("/discipline", wait=tenacity.wait_none())


def test_api_get_treats_non_json_body_as_failure_and_retries():
    session = FakeSession(
        routes={
            _SSO_URL: _Resp("ok"),
            ava.CONTENT_BASE + "/discipline": [
                _Resp("<html>login</html>"),
                _Resp('{"status":"OK","result":{}}'),
            ],
        }
    )
    a = ava.AVA(_FakePortal(session))
    assert a.api_get("/discipline", wait=tenacity.wait_none()) == {
        "status": "OK", "result": {},
    }


def test_prime_sets_primed_and_persists_cookies_once(monkeypatch):
    session = FakeSession(routes={f"https://{ava.AVA_HOST}{ava.AVA_SSO_PATH}": _Resp("ok")})
    a = ava.AVA(_FakePortal(session), account="alice")
    persisted = []
    monkeypatch.setattr(
        "nassaucli.ava.session_store.update_cookies", lambda acc, cookies: persisted.append(acc)
    )
    a.prime()
    assert a._primed is True
    assert a.primes == 1
    assert persisted == ["alice"]
    a.prime()  # já primed, force=False -> no-op
    assert a.primes == 1


def test_trocar_disciplina_raises_when_portal_did_not_navigate_to_ava(monkeypatch):
    a = ava.AVA(_FakePortal(FakeSession()))
    monkeypatch.setattr(a, "discipline", lambda light=False: {})
    monkeypatch.setattr(
        disc_mod,
        "selecionar",
        lambda portal, nome, pausa=0: {"linha": {}, "http": 200, "url_final": "",
                                        "navegou_para_ava": False},
    )
    with pytest.raises(ava.AVAError):
        a.trocar_disciplina("Banco de Dados", pausa=0)


def test_trocar_disciplina_raises_when_ava_opened_a_different_discipline(monkeypatch):
    a = ava.AVA(_FakePortal(FakeSession()))
    respostas = iter([{}, {"uuid": "outra", "name": "Outra Disciplina"}])
    monkeypatch.setattr(a, "discipline", lambda light=False: next(respostas))
    monkeypatch.setattr(
        disc_mod,
        "selecionar",
        lambda portal, nome, pausa=0: {"linha": {}, "http": 200, "url_final": "x",
                                        "navegou_para_ava": True},
    )
    with pytest.raises(ava.AVAError):
        a.trocar_disciplina("Banco de Dados", pausa=0)


def test_trocar_disciplina_succeeds_when_name_matches(monkeypatch):
    a = ava.AVA(_FakePortal(FakeSession()))
    respostas = iter([{}, {"uuid": "u1", "name": "Banco de Dados"}])
    monkeypatch.setattr(a, "discipline", lambda light=False: next(respostas))
    monkeypatch.setattr(
        disc_mod,
        "selecionar",
        lambda portal, nome, pausa=0: {"linha": {}, "http": 200, "url_final": "x",
                                        "navegou_para_ava": True},
    )
    r = a.trocar_disciplina("Banco de Dados", pausa=0)
    assert r["atual"]["name"] == "Banco de Dados"
    assert a._primed is True  # marca como primed sem chamar prime() de novo


class _Resp:
    def __init__(self, text, status_code=200):
        self.text = text
        self.status_code = status_code

    def json(self):
        import json as _json

        return _json.loads(self.text)


# --- fórum, sofia, calendário (achados da varredura ao vivo do SPA) ---

def test_threads_hits_the_threads_endpoint_with_query_params():
    session = FakeSession(
        routes={
            _SSO_URL: _Resp("ok"),
            ava.CONTENT_BASE + "/threads?unit_uuid=general&search=&page=1&limit=10":
                _Resp('{"status":"OK","result":[{"uuid":"t1","title":"Dúvida"}]}'),
        }
    )
    a = ava.AVA(_FakePortal(session))
    assert a.threads() == [{"uuid": "t1", "title": "Dúvida"}]


def test_thread_and_thread_replies_hit_expected_paths():
    session = FakeSession(
        routes={
            _SSO_URL: _Resp("ok"),
            # mais específico primeiro: FakeSession casa por substring ("in"),
            # então "/threads/t1" bateria também em "/threads/t1/replies".
            ava.CONTENT_BASE + "/threads/t1/replies": _Resp('{"status":"OK","result":[]}'),
            ava.CONTENT_BASE + "/threads/t1": _Resp('{"status":"OK","result":{"uuid":"t1"}}'),
        }
    )
    a = ava.AVA(_FakePortal(session))
    assert a.thread("t1") == {"uuid": "t1"}
    assert a.thread_replies("t1") == []


def test_sofia_hits_discipline_sofia():
    session = FakeSession(
        routes={
            _SSO_URL: _Resp("ok"),
            ava.CONTENT_BASE + "/discipline/sofia":
                _Resp('{"status":"OK","result":{"url":"https://sofialti.example/launch"}}'),
        }
    )
    a = ava.AVA(_FakePortal(session))
    assert a.sofia() == {"url": "https://sofialti.example/launch"}


def test_calendar_requires_both_dates_in_the_query():
    """Regressão do bug ao vivo: `?start_date=` sem `end_date` -> 400
    VALIDATION_ERROR no servidor real. `calendar()` precisa mandar os dois."""
    session = FakeSession(
        routes={
            _SSO_URL: _Resp("ok"),
            ava.CONTENT_BASE + "/calendar/summary?start_date=2026-08-01&end_date=2026-08-31":
                _Resp('{"status":"OK","result":[{"date":"2026-08-01","events":[],"count":0}]}'),
        }
    )
    a = ava.AVA(_FakePortal(session))
    assert a.calendar("2026-08-01", "2026-08-31") == [
        {"date": "2026-08-01", "events": [], "count": 0}
    ]


def test_month_ranges_slices_long_intervals():
    chunks = list(ava._month_ranges("2026-07-01", "2027-03-01"))
    assert chunks[0][0] == "2026-07-01"
    assert chunks[-1][1] == "2027-03-01"
    # cada pedaço tem no máximo 31 dias corridos (30 + o dia inicial)
    from datetime import date
    for start, end in chunks:
        assert (date.fromisoformat(end) - date.fromisoformat(start)).days <= 30
    # contíguo: o fim de um pedaço é o dia antes do início do próximo
    from datetime import timedelta
    for (s1, e1), (s2, _e2) in zip(chunks, chunks[1:]):
        assert date.fromisoformat(s2) == date.fromisoformat(e1) + timedelta(days=1)


def test_calendar_events_concatenates_across_month_chunks():
    """Faixa de 8 meses -> várias chamadas a /calendar/<tipo>, resultado
    concatenado (regressão do 400 DATE_RANGE_EXCEEDS_LIMIT visto ao vivo em
    /calendar/bookings para faixas longas)."""
    session = FakeSession(routes={_SSO_URL: _Resp("ok")})
    a = ava.AVA(_FakePortal(session))
    for start, end in ava._month_ranges("2026-07-01", "2027-03-01"):
        url = f"{ava.CONTENT_BASE}/calendar/assessments?start_date={start}&end_date={end}"
        session.routes[url] = _Resp(f'{{"status":"OK","result":[{{"start":"{start}"}}]}}')
    eventos = a.calendar_events("assessments", "2026-07-01", "2027-03-01")
    n_chunks = len(list(ava._month_ranges("2026-07-01", "2027-03-01")))
    assert len(eventos) == n_chunks


def test_calendar_events_rejects_unknown_type():
    a = ava.AVA(_FakePortal(FakeSession()))
    with pytest.raises(ava.AVAError):
        a.calendar_events("boletim", "2026-01-01", "2026-01-31")


# --- auth/me (achado numa varredura de rede, fora de CONTENT_BASE) ---

def test_me_hits_auth_base_not_content_base():
    """`me()` usa AUTH_BASE (`/api/resources/auth`), não CONTENT_BASE — a
    única rota do SPA fora de `student/content` (ver docstring do módulo)."""
    session = FakeSession(
        routes={
            _SSO_URL: _Resp("ok"),
            ava.AUTH_BASE + "/me":
                _Resp('{"status":"OK","result":{"alias":"FULANO DE TAL","key":"01234567"}}'),
        }
    )
    a = ava.AVA(_FakePortal(session))
    assert a.me() == {"alias": "FULANO DE TAL", "key": "01234567"}


def test_my_performance_hits_content_base():
    """`my_performance()` usa CONTENT_BASE (achado na 4ª rodada, só chamado
    pela tela /performances/my-perfomance — ver docstring do módulo)."""
    session = FakeSession(
        routes={
            _SSO_URL: _Resp("ok"),
            ava.CONTENT_BASE + "/my-performance":
                _Resp('{"status":"OK","result":{"pendencies":{"total_remaining":2}}}'),
        }
    )
    a = ava.AVA(_FakePortal(session))
    assert a.my_performance() == {"pendencies": {"total_remaining": 2}}


def test_notices_hits_discipline_notifications():
    """`notices()` — o mural de avisos (`/discipline/notifications`, achado
    lendo o item de menu "Avisos" nos chunks JS), distinto de `threads()`
    (fórum de discussão)."""
    session = FakeSession(
        routes={
            _SSO_URL: _Resp("ok"),
            ava.CONTENT_BASE + "/discipline/notifications":
                _Resp('{"status":"OK","result":[{"uuid":"n1","title":"Aviso",'
                      '"body":"<p>Oi</p>","kind":"reminder"}]}'),
        }
    )
    a = ava.AVA(_FakePortal(session))
    assert a.notices() == [{"uuid": "n1", "title": "Aviso", "body": "<p>Oi</p>",
                             "kind": "reminder"}]


def test_disciplines_owned_hits_content_base():
    """`disciplines_owned()` — cada item vem com o `progress` daquela
    disciplina específica, não só da atual (achado cavando `/disciplines/
    owned` de novo — ver docstring do módulo)."""
    session = FakeSession(
        routes={
            _SSO_URL: _Resp("ok"),
            ava.CONTENT_BASE + "/disciplines/owned":
                _Resp('{"status":"OK","result":[{"uuid":"d1","name":"Cálculo",'
                      '"progress":36,"main_teacher":"FULANO"}]}'),
        }
    )
    a = ava.AVA(_FakePortal(session))
    assert a.disciplines_owned() == [
        {"uuid": "d1", "name": "Cálculo", "progress": 36, "main_teacher": "FULANO"}
    ]


def test_weblinks_takes_the_leaf_uuid_not_a_bare_list():
    """`weblinks(uuid)` — o método antigo (`GET /weblinks/` sem uuid) sempre
    dava `NOT_FOUND`; o real é por folha, mesma família de `file()`/`page()`
    (ver docstring do método e do módulo)."""
    session = FakeSession(
        routes={
            _SSO_URL: _Resp("ok"),
            ava.CONTENT_BASE + "/weblinks/leaf-1":
                _Resp('{"status":"OK","result":{"uuid":"leaf-1","url":"https://example.com"}}'),
        }
    )
    a = ava.AVA(_FakePortal(session))
    assert a.weblinks("leaf-1") == {"uuid": "leaf-1", "url": "https://example.com"}
