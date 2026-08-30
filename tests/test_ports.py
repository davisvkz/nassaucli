"""Pina a conformidade estrutural das implementações reais dos `Protocol`s de
`nassaucli.ports` — o "consumidor" que justifica cada um deles (nenhum
Protocol deste módulo deve sobrar sem pelo menos duas implementações
verificadas aqui; se sobrar, é abstração especulativa e deve ser apagado)."""

from nassaucli import ports
from nassaucli.cli.render import JsonErrorSink, JsonRenderer, TableRenderer
from nassaucli.infra.http.client import Client
from nassaucli.infra.http.portal import Portal
from tests.conftest import FakeClient


def test_json_renderer_satisfies_renderer_protocol():
    assert isinstance(JsonRenderer(), ports.Renderer)


def test_table_renderer_satisfies_renderer_protocol():
    assert isinstance(TableRenderer(), ports.Renderer)


def test_json_error_sink_satisfies_error_sink_protocol():
    assert isinstance(JsonErrorSink(), ports.ErrorSink)


def test_portal_satisfies_portal_like_protocol():
    assert issubclass(Portal, ports.PortalLike)


def test_client_satisfies_portal_like_protocol():
    """`Client` (não só `Portal`) também é `PortalLike`: alguns handlers/
    testes passam um `Client`/`FakeClient` cru como `portal` (ex.:
    `documentos.baixar` contra uma sessão ainda não persistida)."""
    assert issubclass(Client, ports.PortalLike)
    assert issubclass(FakeClient, ports.PortalLike)
