"""Costura de testes: fixtures HTML reais + a rede de rede falsa.

Todo o conhecimento de "onde a rede entra" mora aqui — o resto da suíte não
deve saber como o transporte HTTP é construído. `FakeClient` herda de
`infra.http.client.Client` de verdade (com uma `FakeSession` no lugar do
`curl_cffi`), não reimplementa `_url`/`_request` à parte — ver a docstring
de `FakeClient` abaixo.
"""

import json
import os
import re
from dataclasses import dataclass, field
from typing import Dict, Optional

import pytest

from nassaucli.infra.http.client import Client

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def _read(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as fh:
        return fh.read()


@pytest.fixture(scope="session")
def relatorios_html():
    return _read("relatorios.html")


@pytest.fixture(scope="session")
def meucursohome_html():
    return _read("meucursohome.html")


# --------------------------------------------------------------------------
# Isolamento de filesystem / ambiente — autouse: um teste que esquecer isto
# pode escrever ou apagar a sessão real do desenvolvedor em ~/.config.
# --------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def isolated_config(tmp_path, monkeypatch):
    cfg = tmp_path / "xdg"
    cfg.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(cfg))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("NASSAUCLI_ACCOUNT", raising=False)
    monkeypatch.delenv("NASSAUCLI_COOKIE", raising=False)
    monkeypatch.chdir(tmp_path)
    return cfg / "nassaucli"


# --------------------------------------------------------------------------
# Falsificação de rede
# --------------------------------------------------------------------------

@dataclass
class FakeResponse:
    """Toda a superfície de resposta que o código toca."""

    text: str = ""
    url: str = "https://aluno.uninassau.edu.br/x"
    status_code: int = 200
    headers: Dict[str, str] = field(
        default_factory=lambda: {"content-type": "text/html; charset=utf-8"}
    )
    content: Optional[bytes] = None

    def __post_init__(self):
        if self.content is None:
            self.content = self.text.encode("utf-8")

    def json(self):
        return json.loads(self.text)

    def iter_content(self, chunk_size=65536):
        yield self.content

    def close(self):
        pass


class _FakeCookie:
    def __init__(self, name, value, domain="", path="/"):
        self.name = name
        self.value = value
        self.domain = domain
        self.path = path


class _FakeCookieJar:
    def __init__(self, cookies=None):
        self.jar = [
            _FakeCookie(c["name"], c["value"], c.get("domain") or "", c.get("path") or "/")
            for c in (cookies or [])
        ]

    def set(self, name, value, domain="", path="/"):
        self.jar.append(_FakeCookie(name, value, domain, path))


class FakeSession:
    """Substitui a `curl_cffi.requests.Session` privada de `transport.Client`.

    Superfície usada por ava.py/media.py via `client.raw_session` (acessor
    público desde o passo 12 da migração — antes `client._session`):
    `.get(url, ...)`, `.post(url, ...)`, `.cookies.jar`, `.headers`.
    """

    def __init__(self, cookies=None, routes=None, transcript=None, raise_on=None):
        self.cookies = _FakeCookieJar(cookies)
        self.headers = {}
        self.routes = dict(routes or {})
        self.transcript = list(transcript or [])
        self.raise_on = raise_on
        self.calls = []

    def _respond(self, method, url, **kw):
        self.calls.append((method, url, kw))
        if self.raise_on is not None:
            exc, self.raise_on = self.raise_on, None
            raise exc
        if url in self.routes:  # URL exata: sem ambiguidade possível
            resp = self.routes[url]
            if isinstance(resp, list):
                return resp.pop(0) if resp else resp[-1]
            return resp
        # Escape hatch por substring, pra quando a rota não é a URL completa
        # (ex.: só o nome de um path OutSystems). Arriscado quando duas
        # rotas se prefixam (`/threads/t1` vs `/threads/t1/replies`) — por
        # isso a URL exata acima sempre vence, e é a forma preferida.
        for pattern, resp in self.routes.items():
            if pattern in url:
                if isinstance(resp, list):
                    return resp.pop(0) if resp else resp[-1]
                return resp
        if self.transcript:
            return self.transcript.pop(0)
        raise AssertionError(f"FakeSession: rota não mapeada: {method} {url}")

    def get(self, url, **kw):
        return self._respond("GET", url, **kw)

    def post(self, url, **kw):
        return self._respond("POST", url, **kw)

    def request(self, method, url, **kw):
        return self._respond(method, url, **kw)


class FakeClient(Client):
    """`infra.http.client.Client` DE VERDADE com o transporte trocado por
    uma `FakeSession` — não uma reimplementação paralela. Antes, `FakeClient`
    duplicava `Client._url` verbatim (e já tinha driftado de sutilezas
    novas), e como substituía o `Client` inteiro, o caminho de
    reautenticação (`Client._request`: `_is_login` + replay via `sso.
    establish`) nunca era exercitado por teste nenhum. Herdando de `Client`,
    `_url`/`_is_login`/`_establish`/`_do`/`_request` rodam de verdade; só
    `get`/`post` são sobrepostos, e só para manter `.calls` no formato que
    a suíte inteira já lê (`(method, path, kwargs)`, com `path` relativo —
    não a URL montada)."""

    def __init__(self, cookies=None, host="aluno.uninassau.edu.br", *, routes=None,
                 transcript=None, raise_on_get=None, cookies_out=None):
        # Não chama Client.__init__: criaria (e descartaria) uma sessão
        # curl_cffi real só pra ser substituída na sequência.
        self._host = host
        self._session = FakeSession(cookies=cookies, routes=routes, transcript=transcript)
        self.calls = []
        self.account = None  # alguns colaboradores (screenparams) leem isto
        self._raise_on_get = raise_on_get
        self._cookies_out = cookies_out if cookies_out is not None else (cookies or [])

    def get(self, path, host=None, params=None, headers=None, timeout=45):
        self.calls.append(("GET", path, {"host": host, "params": params, "headers": headers}))
        if self._raise_on_get is not None:
            exc, self._raise_on_get = self._raise_on_get, None
            raise exc
        return super().get(path, host=host, params=params, headers=headers, timeout=timeout)

    def post(self, path, host=None, json_body=None, data=None, headers=None, timeout=45):
        self.calls.append(
            ("POST", path, {"host": host, "json_body": json_body, "data": data, "headers": headers})
        )
        return super().post(path, host=host, json_body=json_body, data=data, headers=headers,
                            timeout=timeout)

    def get_cookies(self):
        return list(self._cookies_out)

    def has_adfs_cookie(self):
        return True


def raise_on_get(exc):
    """Marcador para `FakeClient(raise_on_get=raise_on_get(exc))`."""
    return exc


@pytest.fixture
def fake_client_factory():
    """Fábrica de `FakeClient`, para uso direto (sem passar por `auth.Portal`)."""
    return FakeClient


class _FakeClientHolder:
    """Um `FakeClient` construído sob demanda pelo
    `nassaucli.infra.http.portal.Client` monkeypatchado; guarda o último
    cliente construído para inspeção."""

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.client = None

    def factory(self, cookies=None, host="aluno.uninassau.edu.br"):
        self.client = FakeClient(cookies=cookies, host=host, **self.kwargs)
        return self.client

    @property
    def calls(self):
        return self.client.calls if self.client else []

    def raise_on_get(self, exc):
        """Aplica a exceção ao próximo GET — do cliente já construído (se
        houver) E de qualquer cliente futuro construído por esta fixture."""
        self.kwargs["raise_on_get"] = exc
        if self.client is not None:
            self.client._raise_on_get = exc


@pytest.fixture
def logged_in(monkeypatch):
    """Sessão funcional com a rede falsificada em
    `nassaucli.infra.http.portal.Client` (é lá que `Portal.__init__`
    resolve o nome `Client` — patchear o shim `nassaucli.auth.Client` não
    tem efeito nenhum, já que o código real vive em `infra.http.portal`).

    Não patchear `auth.get_client`: os módulos de comando usam
    `ctx.c.portal()` (Container), não `get_client` diretamente. Patcheando
    `Client`, o `Portal` real roda (`.account`, `_persist`, etc.) e só o
    curl_cffi é deslocado.
    """
    monkeypatch.setenv("NASSAUCLI_COOKIE", "ASPXAUTH=fake")
    holder = _FakeClientHolder()
    monkeypatch.setattr("nassaucli.infra.http.portal.Client", holder.factory)
    return holder


@pytest.fixture
def portal_servindo(monkeypatch):
    """`portal_servindo(html) -> auth.Portal` servindo `html` em todo GET.

    Substitui as três cópias de `_FakePortal` que existiam em
    test_notas/test_documentos/test_menu — o `Portal` real *é* o protocolo.
    """
    from nassaucli.infra.http.portal import Portal

    def _build(html, *, transcript=None):
        monkeypatch.setenv("NASSAUCLI_COOKIE", "ASPXAUTH=fake")
        resp = FakeResponse(text=html)
        client = FakeClient(transcript=list(transcript) if transcript else [resp] * 50)
        monkeypatch.setattr(
            "nassaucli.infra.http.portal.Client", lambda cookies=None, host="x": client
        )
        portal = Portal()
        return portal

    return _build


@dataclass(frozen=True)
class CliResult:
    code: Optional[int]
    sysexit: Optional[int]
    stdout: str
    stderr: str


@pytest.fixture
def run_cli(capsys):
    from nassaucli import cli as cli_mod

    def _run(argv, *, expect_systemexit=False) -> CliResult:
        code = None
        sysexit = None
        try:
            code = cli_mod.main(list(argv))
        except SystemExit as exc:
            sysexit = exc.code
            if not expect_systemexit:
                raise
        captured = capsys.readouterr()
        return CliResult(code=code, sysexit=sysexit, stdout=captured.out, stderr=captured.err)

    return _run


@pytest.fixture
def exploding_handler(monkeypatch):
    """Faz um comando simples (`nassau accounts`) explodir com a exceção dada.

    Único ponto que sabe como o dispatch alcança `session_store.list_accounts`
    — após a refatoração para o registry/Container, só este fixture muda.
    """

    def _install(exc):
        def boom(*a, **k):
            raise exc

        monkeypatch.setattr("nassaucli.infra.storage.session_store.list_accounts", boom)

    return _install


def _como_pagina(html, *, atual):
    """Deriva uma variante "página N" da captura real de `meucursohome.html`
    trocando só o marcador `ListNavigation_CurrentPageNumber`, sem commitar
    um segundo HTML de 265 KB."""
    return re.sub(
        r'(ListNavigation_CurrentPageNumber[^>]*>)\s*\d+',
        lambda m: f"{m.group(1)}{atual}",
        html,
        count=1,
    )


@pytest.fixture
def como_pagina():
    return _como_pagina
