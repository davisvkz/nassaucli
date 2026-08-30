"""`infra.http.sso.establish`: replay SAML sem senha.

Sem fixture real do ADFS (não há captura ao vivo no repo) — as páginas abaixo
são sintéticas, construídas a partir da docstring do módulo (o fluxo de 4
passos), só o suficiente para pinar o comportamento antes de trocar `_field`/
os regexes de HTML por `nassaucli.dom`."""

import base64

import pytest

from nassaucli.infra.http import sso


class _Resp:
    def __init__(self, text="", url="https://x/", status_code=200):
        self.text = text
        self.url = url
        self.status_code = status_code


class _FakeSession:
    def __init__(self, respostas):
        self._respostas = list(respostas)
        self.calls = []

    def get(self, url, **kw):
        self.calls.append(("GET", url, kw))
        return self._respostas.pop(0)

    def post(self, url, **kw):
        self.calls.append(("POST", url, kw))
        return self._respostas.pop(0)


LOGIN_PAGE = """
<html><body>
<form>
<input type="hidden" name="SAMLResquestName" value="{authn}" />
<input type="hidden" name="IdPClientURLName" value="https://fs-educ.sempreser.com.br/adfs/ls/" />
<input type="hidden" name="RelayStateName" value="relay123" />
</form>
</body></html>
"""

ADFS_AUTOPOST_PAGE = """
<html><body onload="document.forms[0].submit()">
<form method="POST" action="https://aluno.uninassau.edu.br/IdP/SSO.aspx">
<input type="hidden" name="SAMLResponse" value="{resp}" />
<input type="hidden" name="RelayState" value="relay123" />
</form>
</body></html>
"""

CREDENTIAL_FORM_PAGE = """
<html><body>
<form>
<input type="text" name="UserName" />
<input type="password" name="Password" />
</form>
</body></html>
"""


def _authn_b64():
    return base64.b64encode(b"<samlp:AuthnRequest>x</samlp:AuthnRequest>").decode()


def test_establish_replays_saml_and_posts_to_form_action():
    login_html = LOGIN_PAGE.format(authn=_authn_b64())
    adfs_html = ADFS_AUTOPOST_PAGE.format(resp="RESP123")
    session = _FakeSession([
        _Resp(text=login_html),
        _Resp(text=adfs_html),
        _Resp(text="ok"),
    ])
    sso.establish(session)

    method, url, kw = session.calls[2]
    assert method == "POST"
    assert url == "https://aluno.uninassau.edu.br/IdP/SSO.aspx"
    assert kw["data"] == {"SAMLResponse": "RESP123", "RelayState": "relay123"}


def test_establish_raises_credential_form_error_when_adfs_asks_password():
    login_html = LOGIN_PAGE.format(authn=_authn_b64())
    session = _FakeSession([
        _Resp(text=login_html),
        _Resp(text=CREDENTIAL_FORM_PAGE),
    ])
    with pytest.raises(sso.CredentialFormError):
        sso.establish(session)


def test_establish_returns_silently_when_already_authenticated():
    session = _FakeSession([_Resp(text="<html>já autenticado, sem AuthnRequest</html>")])
    sso.establish(session)
    assert len(session.calls) == 1  # não chega a tentar o redirect pro ADFS


def test_establish_raises_sso_error_when_authn_present_but_adfs_field_missing():
    login_html = """
    <html><body><form>
    <input type="hidden" name="SAMLResquestName" value="x" />
    </form></body></html>
    """
    session = _FakeSession([_Resp(text=login_html)])
    with pytest.raises(sso.SSOError):
        sso.establish(session)
