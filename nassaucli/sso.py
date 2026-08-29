"""Replay do SSO SAML do Portal do Aluno (sem senha).

O portal é OutSystems Traditional Web com login federado SAML → ADFS. A sessão
da app OutSystems é curta; o navegador a renova silenciosamente completando, via
JS, um AuthnRequest SAML contra o ADFS (`fs-educ.sempreser.com.br/adfs/ls/`)
usando o cookie durável `MSISAuth`.

Este módulo replica exatamente esse fluxo — **sem nenhuma senha**, apenas com o
cookie ADFS que já veio do navegador:

1. GET `/IdP/Login.aspx` → contém o `SAMLRequest` (AuthnRequest) e a URL do ADFS.
2. deflate+base64+urlencode do AuthnRequest → GET no ADFS (Redirect binding).
3. ADFS (com o `MSISAuth` válido) devolve um form auto-post com `SAMLResponse`.
4. POST do `SAMLResponse` em `/IdP/SSO.aspx` → estabelece a sessão da app.

Se o ADFS devolver um formulário de credenciais (o `MSISAuth` expirou), a sessão
não pode ser renovada sem o navegador — sinalizamos para o usuário relogar.
"""

import base64
import re
import zlib
from urllib.parse import quote

from nassaucli.constants import HOST_ALUNO

LOGIN_URL = (
    f"https://{HOST_ALUNO}/IdP/Login.aspx"
    f"?OriginalURL=https%3A%2F%2F{HOST_ALUNO}%2FIdPRouter%2FSelectCourse.aspx"
)


class SSOError(RuntimeError):
    pass


class CredentialFormError(SSOError):
    """ADFS pediu credenciais — o cookie durável expirou; relogar no navegador."""


def _field(html, name):
    m = re.search(
        r"name=['\"]" + re.escape(name) + r"['\"]\s+value=['\"]([^'\"]*)['\"]", html
    )
    if not m:
        m = re.search(
            r"value=['\"]([^'\"]*)['\"]\s+name=['\"]" + re.escape(name) + r"['\"]", html
        )
    return m.group(1) if m else None


def _saml_redirect_url(adfs_url, authn_b64, relay):
    raw_xml = base64.b64decode(authn_b64)
    comp = zlib.compressobj(9, zlib.DEFLATED, -15)  # raw DEFLATE (Redirect binding)
    deflated = comp.compress(raw_xml) + comp.flush()
    url = f"{adfs_url}?SAMLRequest={quote(base64.b64encode(deflated).decode())}"
    if relay:
        url += "&RelayState=" + quote(relay)
    return url


def establish(session) -> None:
    """Renova a sessão da app OutSystems via replay SAML no `session` (curl_cffi).

    Levanta CredentialFormError se o ADFS exigir login, ou SSOError em falha
    inesperada do fluxo.
    """
    # 1) Página de login do IdP com o AuthnRequest.
    r = session.get(LOGIN_URL, timeout=45, allow_redirects=True)
    html = r.text
    authn = _field(html, "SAMLResquestName")  # (sic — nome do campo no portal)
    adfs = _field(html, "IdPClientURLName")
    relay = _field(html, "RelayStateName") or ""
    if not authn or not adfs:
        # Já autenticado? Se a página não é a de login, considera ok.
        if "SAMLResquestName" not in html:
            return
        raise SSOError("Não foi possível extrair o AuthnRequest do IdP.")

    # 2) Redirect binding para o ADFS.
    r2 = session.get(_saml_redirect_url(adfs, authn, relay), timeout=45, allow_redirects=True)
    body = r2.text
    saml_response = _field(body, "SAMLResponse")
    if not saml_response:
        # Sem SAMLResponse: ADFS mostrou tela de credenciais (cookie expirado).
        if (re.search(r'type=[\'"]password[\'"]', body) or "userNameInput" in body
                or "/adfs/ls" in str(r2.url)):
            raise CredentialFormError(
                "A sessão federada (ADFS) expirou. Faça login em "
                "https://aluno.uninassau.edu.br/ no navegador e rode "
                "`nassau login-cookie` de novo."
            )
        raise SSOError("ADFS não retornou SAMLResponse.")

    # 3) Consome a asserção no ACS do IdP → estabelece a sessão da app.
    action = re.search(r'<form[^>]+action="([^"]+)"', body)
    acs = action.group(1) if action else f"https://{HOST_ALUNO}/IdP/SSO.aspx"
    relay_resp = _field(body, "RelayState") or relay
    session.post(
        acs,
        data={"SAMLResponse": saml_response, "RelayState": relay_resp},
        timeout=45,
        allow_redirects=True,
    )
