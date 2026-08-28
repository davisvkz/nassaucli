"""Cliente do AVA — Ser Connect (serconnect.sereducacional.com).

A sala de aula virtual é um SPA Next.js cujo backend expõe uma API de conteúdo
na mesma origem (`/api/resources/student/content`), autenticada pelos cookies
`ubiqua-*` que o SSO SAML do portal define.

Fluxo de auth (sem senha): renova a sessão OutSystems via `sso.establish()` e
então GET em `/Aluno/AVASerConnectSSO.aspx`, que completa o SSO por redirects
HTTP e seta os cookies `ubiqua-access-token`/`ubiqua-discipline`/`ubiqua-origin`.
"""

import time

from nassaucli import session as session_store
from nassaucli import sso
from nassaucli.transport import AuthExpiredError

AVA_HOST = "serconnect.sereducacional.com"
AVA_SSO_PATH = "/Aluno/AVASerConnectSSO.aspx"
CONTENT_BASE = f"https://{AVA_HOST}/api/resources/student/content"


class AVAError(RuntimeError):
    pass


class AVA:
    """Envolve um Portal (auth.Portal) para falar com o Ser Connect."""

    def __init__(self, portal, account=None):
        self.portal = portal
        self.account = account
        self._primed = False

    # --- sessão ---

    def prime(self, force=False):
        """Garante os cookies `ubiqua-*` do Ser Connect na sessão viva."""
        if self._primed and not force:
            return
        s = self.portal.client._session
        try:
            sso.establish(s)
        except sso.CredentialFormError as exc:
            raise AuthExpiredError(str(exc)) from exc
        except sso.SSOError as exc:
            raise AuthExpiredError(f"Falha no SSO do AVA: {exc}") from exc
        # Completa o SSO para o Ser Connect (seta os cookies ubiqua-*).
        s.get(f"https://{self.portal.client._host}{AVA_SSO_PATH}", timeout=60,
              allow_redirects=True)
        self._primed = True
        self._persist()

    def _persist(self):
        if self.account and self.account != "env":
            session_store.update_cookies(self.account, self.portal.client.get_cookies())

    def has_ava_cookie(self):
        return any(
            c.name == "ubiqua-access-token"
            for c in self.portal.client._session.cookies.jar
        )

    # --- API de conteúdo ---

    def api_get(self, path, retries=4):
        """GET em CONTENT_BASE+path; devolve o JSON completo ({status,result}).

        Refaz o prime automaticamente diante da corrida intermitente do SSO
        (respostas de erro/HTML de login).
        """
        s = self.portal.client._session
        headers = {
            "Accept": "application/json, text/plain, */*",
            "Referer": f"https://{AVA_HOST}/home",
        }
        last = None
        for attempt in range(retries):
            self.prime(force=(attempt > 0))
            r = s.get(CONTENT_BASE + path, headers=headers, timeout=60,
                      allow_redirects=True)
            body = r.text.strip()
            if body.startswith("{"):
                try:
                    j = r.json()
                except ValueError:
                    j = None
                if j is not None and j.get("status") == "OK":
                    return j
                last = j if j is not None else body[:200]
            else:
                last = f"HTTP {r.status_code} (não-JSON)"
            time.sleep(0.6)
        raise AVAError(f"API do AVA não respondeu OK para {path}: {last}")

    def _result(self, path):
        return self.api_get(path).get("result")

    def discipline(self, light=False):
        return self._result("/discipline" + ("?light=true" if light else ""))

    def unit(self, uuid):
        return self._result(f"/units/{uuid}")

    def file(self, uuid):
        return self._result(f"/files/{uuid}")

    def progress(self):
        return self._result("/discipline/progress")

    def teachers(self):
        return self._result("/discipline/teachers")

    def calendar(self, start_date=""):
        return self._result(f"/calendar/summary?start_date={start_date}")

    def tutorials(self):
        return self._result("/tutorials")

    def weblinks(self):
        return self._result("/weblinks/")

    def raw(self, path):
        if not path.startswith("/"):
            path = "/" + path
        return self.api_get(path)


def iter_units(discipline):
    """Percorre a árvore `organization` e devolve as UNITS achatadas."""
    out = []

    def walk(node, folder=""):
        if isinstance(node, dict):
            ct = node.get("content_type")
            if ct == "UNITS":
                out.append({
                    "uuid": node.get("uuid"),
                    "name": node.get("name"),
                    "tag": node.get("tag"),
                    "folder": folder,
                })
            name = node.get("name", folder)
            for key in ("content", "organization", "children"):
                if isinstance(node.get(key), list):
                    for c in node[key]:
                        walk(c, name if ct == "FOLDER" else folder)
        elif isinstance(node, list):
            for c in node:
                walk(c, folder)

    walk(discipline)
    return out


def iter_leaves(discipline):
    """Folhas de conteúdo (FILES/WEBLESSONS) achatadas, com a unidade pai."""
    out = []

    def walk(node, unit=None):
        if isinstance(node, dict):
            ct = node.get("content_type")
            cur_unit = node if ct == "UNITS" else unit
            if ct in ("FILES", "WEBLESSONS"):
                out.append({
                    "type": ct,
                    "uuid": node.get("uuid"),
                    "name": node.get("name"),
                    "unit_uuid": (unit or {}).get("uuid") if unit else None,
                    "unit_name": (unit or {}).get("name") if unit else None,
                })
            for key in ("content", "organization", "children"):
                if isinstance(node.get(key), list):
                    for c in node[key]:
                        walk(c, cur_unit)
        elif isinstance(node, list):
            for c in node:
                walk(c, unit)

    walk(discipline)
    return out
