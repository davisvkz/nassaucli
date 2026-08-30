"""`typing.Protocol`s formais para os pontos de extensão que já têm 2+
implementações reais hoje — nada especulativo. Antes deste módulo,
`render.py` e `cli/container.py` já AFIRMAVAM em prosa que existiam
protocolos `Renderer`/`ErrorSink`/`Portal`, mas não havia um único
`Protocol`/ABC no repositório: tudo era duck typing sem nome.

Deliberadamente NÃO tem `SessionFactory`/`MediaDownloader`/
`PostbackTransport` — nenhum tem uma segunda implementação hoje; nomeá-los
agora seria abstração especulativa, não inversão de dependência real.
"""

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class Renderer(Protocol):
    """`JsonRenderer`/`TableRenderer` (render.py) — o que `NassauCommand.
    invoke` precisa pra emitir o payload de sucesso de um comando."""

    def emit(self, data: Any) -> None: ...


@runtime_checkable
class ErrorSink(Protocol):
    """`JsonErrorSink` (render.py) — pra onde vai a mensagem de erro; o exit
    code em si é decidido à parte por `cli/errors.ErrorPolicy`, não por
    quem escreve a mensagem."""

    def fail(self, message: str) -> None: ...


@runtime_checkable
class PortalLike(Protocol):
    """O que o domínio (`documentos`/`estagios`/`pagamentos`/`postback`/...)
    de fato exige de um "portal": `.get`/`.post`. Medido, não adivinhado —
    `.post` só é chamado por `postback.submit`/`postback.osajax`; todo o
    resto do domínio usa só `.get`.

    `.raw_session` deliberadamente NÃO entra aqui: é o vazamento medido pela
    auditoria (Lei de Demeter, hoje `Portal.raw_session`/`Client.raw_session`
    resolvido só por quem baixa mídia de um host fora do portal — `media`,
    `ava`), não algo que o domínio de tela deveria exigir de todo portal.
    `Portal` (infra/http/portal.py) e `FakeClient` (tests/conftest.py, que
    herda de `Client`) são as duas implementações reais."""

    def get(self, path: str, *, host: str = None, params=None,
             headers=None, timeout: int = 45): ...

    def post(self, path: str, *, host: str = None, json_body=None,
              data=None, headers=None, timeout: int = 45): ...
