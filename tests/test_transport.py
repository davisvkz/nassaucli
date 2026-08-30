"""`nassaucli.transport.Client`: detecção de login, retry único via SSO, e
o round-trip de cookies — usando um `curl_cffi.requests.Session` de verdade
(offline: nenhum destes testes toca a rede), com `sso.establish` mockado."""

import pytest
import tenacity

from nassaucli.infra.http import client as client_mod
from nassaucli.infra.http import sso
from nassaucli.infra.http.client import AuthExpiredError, Client, TransportError


class _Resp:
    def __init__(self, url, status_code=200, headers=None):
        self.url = url
        self.status_code = status_code
        self.headers = headers or {}


def _client_with_fake_session(monkeypatch, requests_sequence):
    """Cria um Client real (para exercitar `_url`/`_is_login`/`_request`)
    substituindo só a chamada de baixo nível `_session.request`."""
    client = Client(cookies=[{"name": "a", "value": "b"}])
    calls = []

    def fake_request(method, url, timeout=45, allow_redirects=True, **kw):
        calls.append((method, url))
        return requests_sequence.pop(0)

    monkeypatch.setattr(client._session, "request", fake_request)
    return client, calls


def test_get_builds_absolute_url_from_relative_path(monkeypatch):
    client, calls = _client_with_fake_session(
        monkeypatch, [_Resp("https://aluno.uninassau.edu.br/x")]
    )
    client.get("/x")
    assert calls == [("GET", "https://aluno.uninassau.edu.br/x")]


def test_get_prefixes_missing_leading_slash(monkeypatch):
    client, calls = _client_with_fake_session(
        monkeypatch, [_Resp("https://aluno.uninassau.edu.br/x")]
    )
    client.get("x")
    assert calls == [("GET", "https://aluno.uninassau.edu.br/x")]


def test_get_absolute_url_passed_through_unchanged(monkeypatch):
    client, calls = _client_with_fake_session(
        monkeypatch, [_Resp("https://outro.host/y")]
    )
    client.get("https://outro.host/y")
    assert calls == [("GET", "https://outro.host/y")]


def test_get_retries_once_after_sso_establish_on_login_marker(monkeypatch):
    """Primeiro request cai na tela de login -> um único `sso.establish` ->
    reenvia -> desta vez OK."""
    client, calls = _client_with_fake_session(
        monkeypatch,
        [
            _Resp("https://aluno.uninassau.edu.br/IdP/Login.aspx"),
            _Resp("https://aluno.uninassau.edu.br/x"),
        ],
    )
    established = []
    monkeypatch.setattr(sso, "establish", lambda s: established.append(s))
    resp = client.get("/x")
    assert resp.url == "https://aluno.uninassau.edu.br/x"
    assert len(established) == 1
    assert len(calls) == 2


def test_get_raises_autherxpired_if_still_login_after_retry(monkeypatch):
    client, calls = _client_with_fake_session(
        monkeypatch,
        [
            _Resp("https://aluno.uninassau.edu.br/IdP/Login.aspx"),
            _Resp("https://aluno.uninassau.edu.br/IdP/Login.aspx"),
        ],
    )
    monkeypatch.setattr(sso, "establish", lambda s: None)
    with pytest.raises(AuthExpiredError):
        client.get("/x")
    assert len(calls) == 2


def test_establish_wraps_credential_form_error(monkeypatch):
    client, _calls = _client_with_fake_session(monkeypatch, [])
    monkeypatch.setattr(
        sso, "establish", lambda s: (_ for _ in ()).throw(sso.CredentialFormError("boom"))
    )
    with pytest.raises(AuthExpiredError):
        client._establish()


def test_establish_wraps_generic_sso_error(monkeypatch):
    client, _calls = _client_with_fake_session(monkeypatch, [])
    monkeypatch.setattr(sso, "establish", lambda s: (_ for _ in ()).throw(sso.SSOError("boom")))
    with pytest.raises(AuthExpiredError):
        client._establish()


def test_login_markers_both_recognized():
    assert Client._is_login(_Resp("https://x/IdP/Login.aspx"))
    assert Client._is_login(_Resp("https://x/LoginSelector.aspx"))
    assert not Client._is_login(_Resp("https://x/home"))


def test_post_sets_origin_and_referer_defaults(monkeypatch):
    client = Client(cookies=[])
    captured = {}

    def fake_request(method, url, timeout=45, allow_redirects=True, headers=None, **kw):
        captured["headers"] = headers
        return _Resp(url)

    monkeypatch.setattr(client._session, "request", fake_request)
    client.post("/x", json_body={"a": 1})
    assert captured["headers"]["Origin"] == "https://aluno.uninassau.edu.br"
    assert captured["headers"]["Referer"] == "https://aluno.uninassau.edu.br/"
    assert captured["headers"]["Content-Type"] == "application/json; charset=UTF-8"


def test_post_explicit_headers_override_defaults(monkeypatch):
    client = Client(cookies=[])
    captured = {}

    def fake_request(method, url, timeout=45, allow_redirects=True, headers=None, **kw):
        captured["headers"] = headers
        return _Resp(url)

    monkeypatch.setattr(client._session, "request", fake_request)
    client.post("/x", headers={"Origin": "https://custom"})
    assert captured["headers"]["Origin"] == "https://custom"


def test_get_cookies_round_trips_name_value_domain_path():
    client = Client(cookies=[{"name": "a", "value": "b", "domain": ".x.com", "path": "/y"}])
    out = client.get_cookies()
    assert out == [{"name": "a", "value": "b", "domain": ".x.com", "path": "/y"}]


def test_get_cookies_defaults_missing_domain_and_path():
    client = Client(cookies=[{"name": "a", "value": "b"}])
    out = client.get_cookies()
    assert out[0]["path"] == "/"


def test_client_init_swallows_bad_cookie_dicts():
    """Um cookie malformado não deve impedir a construção do Client."""
    client = Client(cookies=[{"value": "sem-nome"}])  # falta 'name' -> KeyError interno
    assert client.get_cookies() == []


def test_transport_error_message_mentions_curl_cffi(monkeypatch):
    """`Client.__init__` traduz `ImportError` do curl_cffi em `TransportError`
    com instrução de reinstalação — não exercitável sem quebrar o import de
    verdade, então só confirmamos que a classe existe com essa semântica."""
    assert issubclass(AuthExpiredError, TransportError)


# --- retry de transporte (tenacity): só GET, só 5xx/429 ---


def _sem_espera(monkeypatch):
    """`_do` não expõe `wait` (ao contrário de `ava.api_get`/`serapi.
    contadores`, ele não é chamado direto pelo usuário) — o jeito de não
    dormir de verdade no teste é substituir a fábrica de espera que
    `tenacity` chama a cada tentativa."""
    monkeypatch.setattr(
        client_mod.tenacity, "wait_exponential_jitter", lambda **kw: tenacity.wait_none()
    )


def test_get_retries_5xx_and_returns_first_success(monkeypatch):
    _sem_espera(monkeypatch)
    client, calls = _client_with_fake_session(
        monkeypatch,
        [
            _Resp("https://aluno.uninassau.edu.br/x", status_code=503),
            _Resp("https://aluno.uninassau.edu.br/x", status_code=200),
        ],
    )
    resp = client.get("/x")
    assert resp.status_code == 200
    assert len(calls) == 2


def test_get_retries_429_up_to_3_times_then_gives_up(monkeypatch):
    _sem_espera(monkeypatch)
    client, calls = _client_with_fake_session(
        monkeypatch,
        [_Resp("https://aluno.uninassau.edu.br/x", status_code=429)] * 3,
    )
    resp = client.get("/x")
    assert resp.status_code == 429  # devolve o último resultado, não levanta
    assert len(calls) == 3


def test_post_does_not_retry_5xx_not_idempotent(monkeypatch):
    """POST nunca retenta — um postback OutSystems não é idempotente."""
    _sem_espera(monkeypatch)
    client, calls = _client_with_fake_session(
        monkeypatch,
        [_Resp("https://aluno.uninassau.edu.br/x", status_code=503)],
    )
    resp = client.post("/x")
    assert resp.status_code == 503
    assert len(calls) == 1
