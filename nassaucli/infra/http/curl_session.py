"""Ponto único de construção de sessões curl_cffi impersonando Chrome
(obrigatório p/ passar no Akamai) — antes espalhado em 3 lugares
(`transport.Client.__init__`, `media.resolve_video`, `media.download`).

Duas variantes DELIBERADAMENTE distintas, não uma função com um parâmetro
"modo": `create_portal()` adiciona os headers que `Client` sempre mandou
pro portal (User-Agent/Accept-Language/Accept coerentes com o
`impersonate`); `create()` é uma sessão anônima "crua", usada contra CDNs
externos (Spalla, S3) que nunca receberam esses headers — unificar as duas
mudaria o que é enviado pra esses hosts.
"""

from nassaucli.constants import USER_AGENT


def create():
    """Sessão anônima, sem headers extras do portal."""
    from curl_cffi import requests as _cffi

    return _cffi.Session(impersonate="chrome")


def create_portal():
    """Sessão com os headers que `infra.http.client.Client` sempre mandou."""
    session = create()
    session.headers.update({
        "User-Agent": USER_AGENT,
        "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
        "Accept": "text/html,application/xhtml+xml,application/json,*/*;q=0.8",
    })
    return session
