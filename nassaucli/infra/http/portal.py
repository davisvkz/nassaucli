"""Ponte entre a sessão salva e o cliente HTTP, com persistência de cookies."""

from typing import Optional

from nassaucli.constants import DEFAULT_HOST
from nassaucli.infra.http.client import Client
from nassaucli.infra.storage import session_store as session


class NoSessionError(RuntimeError):
    pass


class Portal:
    """Sessão do portal para uma conta: constrói o Client e persiste os cookies
    renovados (via SSO) de volta ao disco após cada request bem-sucedido."""

    def __init__(self, account: Optional[str] = None, host: str = DEFAULT_HOST):
        self.account = account or session.active_account()
        sess = session.load_session(self.account)
        if not sess or not sess.get("cookies"):
            raise NoSessionError(
                "Nenhuma sessão ativa. Rode `nassau login` "
                "(faça login em https://aluno.uninassau.edu.br/ no navegador antes)."
            )
        self.client = Client(cookies=sess["cookies"], host=host)

    @property
    def raw_session(self):
        """Delega pro `Client.raw_session` interno — evita que quem quer
        falar direto com um host fora do portal (AVA, mirror de SCORM,
        download) precise alcançar `portal.client.raw_session` (Lei de
        Demeter: dois pontos, e conhecimento da estrutura interna do
        `Portal`)."""
        return self.client.raw_session

    def _persist(self):
        if self.account and self.account != "env":
            session.update_cookies(self.account, self.client.get_cookies())

    def get(self, path, host=None, params=None, headers=None, timeout=45):
        resp = self.client.get(path, host=host, params=params, headers=headers, timeout=timeout)
        self._persist()
        return resp

    def post(self, path, host=None, json_body=None, data=None, headers=None, timeout=45):
        resp = self.client.post(path, host=host, json_body=json_body, data=data,
                                headers=headers, timeout=timeout)
        self._persist()
        return resp
