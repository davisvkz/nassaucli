"""Cliente do AVA — Ser Connect (serconnect.sereducacional.com).

A sala de aula virtual é um SPA Next.js cujo backend expõe uma API de conteúdo
na mesma origem (`/api/resources/student/content`), autenticada pelos cookies
`ubiqua-*` que o SSO SAML do portal define.

Fluxo de auth (sem senha): renova a sessão OutSystems via `sso.establish()` e
então GET em `/Aluno/AVASerConnectSSO.aspx`, que completa o SSO por redirects
HTTP e seta os cookies `ubiqua-access-token`/`ubiqua-discipline`/`ubiqua-origin`.
"""

import time

from nassaucli import disciplinas as disc_mod
from nassaucli.infra.http import sso
from nassaucli.infra.http.client import AuthExpiredError
from nassaucli.infra.storage import session_store

AVA_HOST = "serconnect.sereducacional.com"
AVA_SSO_PATH = "/Aluno/AVASerConnectSSO.aspx"
CONTENT_BASE = f"https://{AVA_HOST}/api/resources/student/content"
SCORM_PLAY_PATH = "/api/resources/scorms/play/{uuid}"


class AVAError(RuntimeError):
    pass


class AVA:
    """Envolve um Portal (auth.Portal) para falar com o Ser Connect."""

    def __init__(self, portal, account=None):
        self.portal = portal
        self.account = account
        self._primed = False
        self.primes = 0  # nº de re-primes efetivos; usado p/ detectar deriva de sessão

    # --- sessão ---

    def prime(self, force=False):
        """Garante os cookies `ubiqua-*` do Ser Connect na sessão viva.

        Isto SEMPRE refaz o replay SAML (`sso.establish`) e devolve a
        disciplina "padrão" da sessão — se uma disciplina diferente foi
        selecionada via `trocar_disciplina()`, chamar `prime(force=True)`
        depois DESFAZ essa seleção. Ver `trocar_disciplina`.
        """
        if self._primed and not force:
            return
        s = self.portal.client.raw_session
        try:
            sso.establish(s)
        except sso.CredentialFormError as exc:
            raise AuthExpiredError(str(exc)) from exc
        except sso.SSOError as exc:
            raise AuthExpiredError(f"Falha no SSO do AVA: {exc}") from exc
        # Completa o SSO para o Ser Connect (seta os cookies ubiqua-*).
        s.get(f"https://{self.portal.client.host}{AVA_SSO_PATH}", timeout=60,
              allow_redirects=True)
        self._primed = True
        self.primes += 1
        self._persist()

    def trocar_disciplina(self, nome, pausa=disc_mod.PAUSA_PADRAO):
        """Troca a disciplina "atual" do AVA para `nome`, via postback no portal.

        Confirmado por teste manual: quando a disciplina já começou, o
        postback do botão "Sala de Aula Virtual" segue o redirect inteiro e
        já deixa os cookies `ubiqua-*` prontos — por isso aqui NÃO se chama
        `prime()` de novo (isso refaria o SSO e voltaria para a disciplina
        "padrão" da sessão). Quando a disciplina ainda não começou, o
        postback não navega a lugar nenhum e nada muda.

        Levanta `AVAError` se a troca não confirmar (disciplina não iniciada,
        ou o AVA abriu outra) — nunca deixa a chamada seguir "na dúvida".
        """
        try:
            antes = self.discipline(light=True) or {}
        except AVAError:
            antes = {}

        sel = disc_mod.selecionar(self.portal, nome, pausa=pausa)
        if not sel["navegou_para_ava"]:
            raise AVAError(
                f"'{nome}': o portal não abriu a Sala de Aula Virtual "
                "(a disciplina provavelmente ainda não começou)."
            )

        self._primed = True  # o postback já fez o SSO; não repetir via prime()
        depois = self.discipline(light=True) or {}

        if disc_mod.combina(depois.get("name"), nome):
            return {"selecao": sel, "anterior": antes, "atual": depois}
        if antes.get("uuid") and depois.get("uuid") == antes.get("uuid"):
            raise AVAError(
                f"A troca para '{nome}' não surtiu efeito: o AVA continua em "
                f"'{antes.get('name')}'."
            )
        raise AVAError(
            f"Esperava '{nome}' mas o AVA abriu '{depois.get('name')}'. "
            "Abortando para não baixar conteúdo trocado."
        )

    def _persist(self):
        if self.account and self.account != "env":
            session_store.update_cookies(self.account, self.portal.client.get_cookies())

    def has_ava_cookie(self):
        return any(
            c.name == "ubiqua-access-token"
            for c in self.portal.client.raw_session.cookies.jar
        )

    # --- API de conteúdo ---

    def api_get(self, path, retries=4):
        """GET em CONTENT_BASE+path; devolve o JSON completo ({status,result}).

        Refaz o prime automaticamente diante da corrida intermitente do SSO
        (respostas de erro/HTML de login).
        """
        s = self.portal.client.raw_session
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

    def page(self, uuid):
        """Uma "webaula": `{"name", "body" (HTML com um link, geralmente
        Spalla), "visible", "start_date", "end_date"}`."""
        return self._result(f"/pages/{uuid}")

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

    def scorm_launcher_html(self, scorm_uuid, timeout=60):
        """GET a página de lançamento de um pacote SCORM (`unit["scorm"]["uuid"]`).

        Fora de `CONTENT_BASE`/`api_get`: é um path diferente
        (`/api/resources/scorms/play/{uuid}`) que devolve HTML, não JSON — o
        wrapper com o shim `window.API` (SCORM 1.2/2004) cujo `<iframe>`
        aponta para o pacote real em `/api/scorms/{package_uuid}/play/...`.
        """
        self.prime()
        s = self.portal.client.raw_session
        url = f"https://{AVA_HOST}{SCORM_PLAY_PATH.format(uuid=scorm_uuid)}"
        r = s.get(url, params={"source": "library"}, headers={
            "Referer": f"https://{AVA_HOST}/home",
        }, timeout=timeout)
        if r.status_code != 200:
            raise AVAError(f"SCORM launcher HTTP {r.status_code} para {scorm_uuid}")
        return r.text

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
    """Folhas de conteúdo (FILES/WEBLESSONS/PAGES) achatadas, com a unidade pai.

    `PAGES` são "webaulas" — uma página com um link (geralmente pra gravação
    Spalla de uma aula ao vivo) em `page["body"]` (HTML); ver `AVA.page()`.
    """
    out = []

    def walk(node, unit=None):
        if isinstance(node, dict):
            ct = node.get("content_type")
            cur_unit = node if ct == "UNITS" else unit
            if ct in ("FILES", "WEBLESSONS", "PAGES"):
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
