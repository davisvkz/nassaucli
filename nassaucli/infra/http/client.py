"""Transporte HTTP: curl_cffi impersonando Chrome (obrigatório p/ passar no Akamai).

Renova a sessão da app OutSystems automaticamente via replay SAML (ver sso.py)
quando um request cai na tela de login — usando só o cookie ADFS durável, sem
senha.
"""

from typing import Dict, List, Optional

import tenacity

from nassaucli.constants import DEFAULT_HOST
from nassaucli.infra.http import curl_session, sso

LOGIN_MARKERS = ("/IdP/Login.aspx", "/LoginSelector.aspx")
# 5xx (erro do servidor) + 429 (rate limit) — status que valem retentar.
# Só em GET: os postbacks OutSystems não são idempotentes, e um replay de
# POST em cima de um 5xx pode duplicar uma ação (ex.: gerar PIX duas vezes).
_STATUS_RETENTAVEIS = (429, 500, 502, 503, 504)


class TransportError(RuntimeError):
    pass


class AuthExpiredError(TransportError):
    """Sessão inválida/expirada — usuário precisa refazer login."""


class Client:
    def __init__(self, cookies: Optional[List[Dict]] = None, host: str = DEFAULT_HOST):
        try:
            self._session = curl_session.create_portal()
        except ImportError as exc:  # pragma: no cover
            raise TransportError(
                "curl_cffi não instalado. Reinstale a CLI com `uv tool install --editable .`"
            ) from exc

        self._host = host
        for c in cookies or []:
            try:
                self._session.cookies.set(
                    c["name"], c["value"], domain=c.get("domain") or "", path=c.get("path") or "/"
                )
            except Exception:
                pass

    # --- estado da sessão ---

    @property
    def raw_session(self):
        """A sessão curl_cffi crua — escape hatch pra quem precisa falar
        direto com um host fora do portal (AVA, mirror de SCORM). Público
        de propósito: `ava.py`/`ava_download.py` alcançavam `client._session`
        (privado) antes; isto documenta o acesso em vez de escondê-lo."""
        return self._session

    @property
    def host(self) -> str:
        return self._host

    def get_cookies(self) -> List[Dict]:
        out = []
        for c in self._session.cookies.jar:
            out.append(
                {"name": c.name, "value": c.value, "domain": c.domain, "path": c.path or "/"}
            )
        return out

    def has_adfs_cookie(self) -> bool:
        return any(c.name.startswith("MSISAuth") for c in self._session.cookies.jar)

    # --- helpers ---

    def _url(self, path: str, host: Optional[str] = None) -> str:
        if path.startswith("http://") or path.startswith("https://"):
            return path
        host = host or self._host
        if not path.startswith("/"):
            path = "/" + path
        return f"https://{host}{path}"

    @staticmethod
    def _is_login(resp) -> bool:
        final = str(getattr(resp, "url", "") or "")
        return any(m in final for m in LOGIN_MARKERS)

    def _establish(self) -> None:
        try:
            sso.establish(self._session)
        except sso.CredentialFormError as exc:
            raise AuthExpiredError(str(exc)) from exc
        except sso.SSOError as exc:
            raise AuthExpiredError(
                f"Falha ao renovar a sessão federada: {exc}. Rode `nassau login`."
            ) from exc

    def _do(self, method: str, url: str, **kw):
        timeout = kw.pop("timeout", 45)

        def _uma_tentativa():
            return self._session.request(method, url, timeout=timeout,
                                         allow_redirects=True, **kw)

        if method != "GET":
            return _uma_tentativa()

        # Retry com backoff só em GET, só para 5xx/429 — ver `_STATUS_RETENTAVEIS`.
        for tentativa in tenacity.Retrying(
            stop=tenacity.stop_after_attempt(3),
            wait=tenacity.wait_exponential_jitter(initial=0.5, max=6),
            retry=tenacity.retry_if_result(
                lambda r: getattr(r, "status_code", None) in _STATUS_RETENTAVEIS
            ),
            retry_error_callback=lambda state: state.outcome.result(),
        ):
            # `AttemptManager.__exit__` zera o resultado pra None ao sair do
            # `with` sem exceção — por isso `set_result` roda DEPOIS, não
            # dentro do bloco (senão o `__exit__` sobrescreveria de volta).
            with tentativa:
                resp = _uma_tentativa()
            tentativa.retry_state.set_result(resp)
        return resp

    def _request(self, method: str, path: str, host: Optional[str], headers: Optional[Dict],
                 timeout: int, **kw):
        url = self._url(path, host)
        h = dict(headers or {})
        resp = self._do(method, url, headers=h, timeout=timeout, **kw)
        if self._is_login(resp):
            # Sessão da app expirou → replay SAML (sem senha) e tenta de novo.
            self._establish()
            resp = self._do(method, url, headers=h, timeout=timeout, **kw)
            if self._is_login(resp):
                raise AuthExpiredError(
                    "Não foi possível autenticar. Faça login em "
                    "https://aluno.uninassau.edu.br/ no navegador e rode `nassau login`."
                )
        return resp

    def get(self, path: str, host: Optional[str] = None, params: Optional[Dict] = None,
            headers: Optional[Dict] = None, timeout: int = 45):
        return self._request("GET", path, host, headers, timeout, params=params)

    def post(self, path: str, host: Optional[str] = None, json_body=None, data=None,
             headers: Optional[Dict] = None, timeout: int = 45):
        origin_host = host or self._host
        h = {}
        if json_body is not None:
            h["Content-Type"] = "application/json; charset=UTF-8"
        h.setdefault("Origin", f"https://{origin_host}")
        h.setdefault("Referer", f"https://{origin_host}/")
        h.update(headers or {})
        return self._request("POST", path, host, h, timeout, json=json_body, data=data)
