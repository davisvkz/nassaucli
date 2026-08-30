"""Cliente do AVA — Ser Connect (serconnect.sereducacional.com).

A sala de aula virtual é um SPA Next.js cujo backend expõe uma API de conteúdo
na mesma origem (`/api/resources/student/content`), autenticada pelos cookies
`ubiqua-*` que o SSO SAML do portal define.

Fluxo de auth (sem senha): renova a sessão OutSystems via `sso.establish()` e
então GET em `/Aluno/AVASerConnectSSO.aspx`, que completa o SSO por redirects
HTTP e seta os cookies `ubiqua-access-token`/`ubiqua-discipline`/`ubiqua-origin`.

Rotas descobertas lendo o bundle JS do SPA (Next.js), todas sob `CONTENT_BASE`:
`/threads` (fórum), `/discipline/sofia` (plano de estudos LTI Sofia), e
`/calendar/{assessments,bookings,academic,terms}` (o calendário "de verdade";
`/calendar/summary` só devolve marcadores por dia, não os eventos). Sondas
negativas confirmadas (não gastar tempo re-testando): `/activities`,
`/assignments`, `/grades`, `/evaluations`, `/notifications`, `/frequency`,
`/attendance`, `/forum`, `/messages` — todos `NOT_FOUND`.

Segunda rodada de sondagem (ainda mais exaustiva, ~90 paths numa sessão só):
`/profile`, `/student`, `/me`, `/disciplines`, `/enrollments`, `/banners`,
`/announcements`, `/warnings`, `/library`, `/books`, `/faq`, `/help`,
`/glossary`, `/bibliography`, `/schedule`, `/mediators`, `/ranking`,
`/gamification`, `/badges`, `/certificates`, `/surveys`, `/nps`,
`/favorites`, `/bookmarks`, `/annotations`, `/notes`, `/highlights`,
`/downloads`, `/discipline/summary`, `/discipline/units`, `/discipline/menu`,
`/discipline/plan`, `/syllabus`, `/statistics`, `/quizzes`, `/exams`,
`/tasks`, `/deliveries`, `/submissions`, `/portfolio` (e as variantes
`/discipline/<nome>` de cada uma) — todos `NOT_FOUND` também. Bases
alternativas de API no mesmo host (`/api/resources/student` sem sufixo,
`/api/resources`, `/api/student`, `/api`, `/api/scorms`, `/api/health`,
`/api/version`) → 404 puro (nem chega a devolver o envelope `{status,error}`
do Ubiqua). Conclusão: a API de conteúdo do Ser Connect está mapeada por
completo — não vale a pena sondar mais.

Terceira rodada (varredura de rede com um Chrome real, playwright): fora de
`CONTENT_BASE`, o SPA só chama UMA rota a mais em toda navegação —
`GET /api/resources/auth/me` (ver `AUTH_BASE`/`AVA.me()`), sempre presente,
inclusive em páginas fora do AVA de conteúdo. Também mapeada nessa varredura:
`/api/resources/{notifications,pages,units,enrollments,courses,disciplines,
permissions,weblinks,tutorials}` (sem o prefixo `student/content`) EXISTEM,
mas devolvem `403 CANNOT_ACCESS_CONTENT` — são de outro papel (professor/admin
do Ubiqua); um `Authorization: Bearer <ubiqua-access-token>` não muda nada.
`/api/resources/student/content/threads` é alias do endpoint sem prefixo
`student/content` — mesmo payload, mesma resposta. Fora isso, nenhuma tela de
`aluno.uninassau.edu.br` faz XHR/fetch próprio: o resto do tráfego capturado
é só telemetria (Google Analytics, Clicky, mPulse, Akamai) — não existe API
JSON escondida em nenhuma outra tela do portal, exceto `serapi.py`.

4ª rodada (navegação dentro do próprio SPA, além da home): `/profile`,
`/notifications` e `/settings` não existem como rota do front (o React
Router devolve 404 client-side; nenhum XHR novo é disparado) — só ficam
os mesmos GETs de sempre (`auth/me`, `discipline`, `discipline/progress`,
`discipline/teachers`, `calendar/summary`) refeitos a cada troca de rota.
`progress()`, `teachers()`, `tutorials()` e `weblinks()`, já expostos abaixo,
cobrem o que essas telas mostrariam.

Um achado real desta rodada: baixando os chunks JS de verdade do Next.js
(não só os 2 chunks do SDK do GrowthBook capturados antes) e navegando pras
rotas `/performances/my-perfomance`, `/libraries` e `/home/my-calendar`,
apareceu `GET /my-performance` (ver `AVA.my_performance()`) — não estava em
nenhuma sondagem anterior porque só é chamado nessa tela específica.
`/libraries` só reusa `/discipline?is_ebook=true` (mesmo shape de
`discipline()`, acessível via `raw()` se algum dia for útil filtrar por
isso) e `/home/my-calendar` só repete os 4 `/calendar/<tipo>` que
`calendar_events()` já cobre. `/home/your-studies` não existe (404
client-side, igual `/profile`).

Um segundo achado real, lendo o item de menu "Avisos" (`notices` no bundle,
ícone de megafone) e navegando pra `/notices`: `GET /discipline/notifications`
(ver `AVA.notices()`) — o mural de recados da disciplina atual, distinto do
fórum. A mesma tela também chama `/disciplines/owned` — na hora parecia só
redundante com `discipline()`/`disciplinas listar`, mas cavando de novo (ver
`disciplines_owned()`) ficou claro que cada item vem com o `progress` DAQUELA
disciplina específica, não só da atual — dá pra ver o progresso de todo mundo
sem `trocar_disciplina()`. `/education_level_links` (um único link externo,
"Trilha Despertar") continua só acessível via `raw()`, sem método dedicado.
Com isso a API de conteúdo do Ser Connect segue mapeada por completo.

Um terceiro achado, pedindo pra cavar mais fundo em `/discipline/progress`
e `/discipline/teachers`: os dois já eram só o que pareciam (`progress` é um
inteiro isolado, `teachers` é o roster completo — nenhuma variante de rota
sobrou pra achar). Mas a mesma escavação, olhando a árvore inteira de
`discipline()` em busca de campos "progress/status/finished", achou um bug
de cobertura: `weblessonsContent` é um array IRMÃO de `content`/
`organization` em cada nó — as aulas ao vivo (link do Teams, `start_date`,
`status` `SCHEDULED`/`INITIATED`, `recording`) — e `iter_leaves()` nunca
descia nele. Corrigido: agora emite essas folhas com os campos extras
`url`/`start_date`/`status`/`recording` (`None` nas `WEBLESSONS` que vêm de
dentro de `content`, que não têm esses campos). `ava_download` nunca soube
baixar `WEBLESSONS` (só `FILES`/`PAGES`), então isso não afeta `ava baixar`.

Um quarto pedido — cavar mais em `calendario`/`weblinks` — achou um bug
oposto ao de `weblessonsContent`: dessa vez o método já existente estava
QUEBRADO. `weblinks()` chamava `GET /weblinks/` sem uuid, que sempre
devolvia `NOT_FOUND` (nenhum teste ao vivo pegou isso porque nenhuma
sondagem anterior tinha uma folha `WEBLINK` numa disciplina real pra
exercitar o comando). Lendo o dispatcher de clique do SPA nos chunks JS, a
chamada de verdade é `GET /weblinks/{uuid}` — o uuid da PRÓPRIA folha
`WEBLINK`, resolvida como `file()`/`page()`/`unit()`. Corrigido; `uuid`
agora é obrigatório. O mesmo dispatcher trata `LTI` do mesmo jeito, então
`iter_leaves()` passou a incluir os dois tipos (nenhuma das 3 disciplinas
desta conta tem uma folha `WEBLINK`/`LTI` pra confirmar um 200 de verdade,
mas a rota responde `UNAUTHORIZED` — não `NOT_FOUND` — pra um uuid
inventado, confirmando que o path em si está certo). `calendario`, em
contraste, não tinha nada pra achar: os dropdowns de evento (`BOOKING`/
`ASSESSMENT`) só renderizam o item que `calendar_events()` já traz, sem
chamada extra — API já mapeada por completo desde a 1ª rodada.

Um quinto pedido — cavar mais em `tutoriais`/`raw` — achou mais um tipo de
folha esquecido, na mesma veia de `WEBLINK`/`LTI`: `content_type ===
"TUTORIAL"` também aparece na árvore de `discipline()` (distinto da lista
solta de `/tutorials`), com a URL já embutida (`leaf["url"]`, aberta direto,
sem resolver por uuid como `WEBLINK`). Ver `iter_leaves()`. `raw()` em si não
tinha nada pra achar — é só o `GET` genérico usado pra sondar todo o resto;
deliberadamente sem `POST`/`PUT` (a CLI é somente-leitura por decisão de
projeto, não por limitação da API).
"""

from datetime import date, timedelta

import tenacity

from nassaucli import disciplinas as disc_mod
from nassaucli.constants import HOST_AVA as AVA_HOST
from nassaucli.infra.http import sso
from nassaucli.infra.http.client import AuthExpiredError
from nassaucli.infra.storage import session_store

AVA_SSO_PATH = "/Aluno/AVASerConnectSSO.aspx"
CONTENT_BASE = f"https://{AVA_HOST}/api/resources/student/content"
AUTH_BASE = f"https://{AVA_HOST}/api/resources/auth"
SCORM_PLAY_PATH = "/api/resources/scorms/play/{uuid}"

# `/calendar/<tipo>` — ver docstring do módulo.
CALENDAR_TYPES = ("assessments", "bookings", "academic", "terms")


def _month_ranges(start_date, end_date):
    """Fatia [start_date, end_date] (strings "YYYY-MM-DD") em pedaços de até
    um mês corrido — `/calendar/bookings` rejeita faixas maiores com
    `DATE_RANGE_EXCEEDS_LIMIT`; os outros tipos toleram, mas fatiar sempre é
    inofensivo e mantém um único código de chamada."""
    d0 = date.fromisoformat(start_date)
    d1 = date.fromisoformat(end_date)
    if d1 < d0:
        raise ValueError(f"end_date ({end_date}) é anterior a start_date ({start_date}).")
    cur = d0
    while cur <= d1:
        nxt = min(cur + timedelta(days=30), d1)
        yield cur.isoformat(), nxt.isoformat()
        cur = nxt + timedelta(days=1)


class AVAError(RuntimeError):
    pass


class _RespostaNaoOk(Exception):
    """Sinaliza pro `tenacity.Retrying` de `AVA.api_get` que a tentativa não
    trouxe `{"status": "OK"}` — nunca escapa de `api_get` (vira `AVAError`)."""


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

    def api_get(self, path, retries=4, base=CONTENT_BASE, wait=None):
        """GET em `base`+path; devolve o JSON completo ({status,result}).

        `base` default é `CONTENT_BASE` (compatível com todos os chamadores
        atuais); `AVA.me()` passa `AUTH_BASE`.

        Refaz o prime automaticamente diante da corrida intermitente do SSO
        (respostas de erro/HTML de login). Backoff exponencial com jitter
        (`tenacity`) entre tentativas — antes era um `time.sleep(0.6)` fixo.
        `wait` é injetável (ex.: `tenacity.wait_none()`) para os testes não
        dormirem de verdade.
        """
        s = self.portal.client.raw_session
        headers = {
            "Accept": "application/json, text/plain, */*",
            "Referer": f"https://{AVA_HOST}/home",
        }
        tentativa = {"n": 0}
        ultimo = {"valor": None}

        def _uma_tentativa():
            self.prime(force=(tentativa["n"] > 0))
            tentativa["n"] += 1
            r = s.get(base + path, headers=headers, timeout=60, allow_redirects=True)
            body = r.text.strip()
            if body.startswith("{"):
                try:
                    j = r.json()
                except ValueError:
                    j = None
                if j is not None and j.get("status") == "OK":
                    return j
                ultimo["valor"] = j if j is not None else body[:200]
            else:
                ultimo["valor"] = f"HTTP {r.status_code} (não-JSON)"
            raise _RespostaNaoOk()

        padrao = tenacity.wait_exponential_jitter(initial=0.6, max=8)
        try:
            for tentativa_retry in tenacity.Retrying(
                stop=tenacity.stop_after_attempt(retries),
                wait=wait if wait is not None else padrao,
                retry=tenacity.retry_if_exception_type(_RespostaNaoOk),
                reraise=True,
            ):
                with tentativa_retry:
                    resultado = _uma_tentativa()
        except _RespostaNaoOk:
            raise AVAError(f"API do AVA não respondeu OK para {path}: {ultimo['valor']}") from None
        return resultado

    def _result(self, path, base=CONTENT_BASE):
        return self.api_get(path, base=base).get("result")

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

    def disciplines_owned(self):
        """`/disciplines/owned` (achado cavando `/disciplines/owned` pedindo
        mais de `progress()`/`teachers()`): progresso e professor principal
        de CADA disciplina com conteúdo carregado no AVA — sem precisar
        `trocar_disciplina()` uma a uma. É um subconjunto de `nassau ava
        disciplinas` (que lista TODAS as matrículas do semestre via o
        portal): só entram aqui as que já têm turma/conteúdo no Ser Connect."""
        return self._result("/disciplines/owned")

    def calendar(self, start_date, end_date):
        """Marcadores por dia (`{date, events: [...], count}`), não os eventos
        em si — a API exige os dois limites da faixa. Para os eventos de
        verdade, use `calendar_events`."""
        return self._result(
            f"/calendar/summary?start_date={start_date}&end_date={end_date}"
        )

    def calendar_events(self, tipo, start_date, end_date):
        """Eventos reais de um tipo (`CALENDAR_TYPES`) na faixa pedida.

        Fatia a faixa em blocos de até um mês (ver `_month_ranges`) porque
        `/calendar/bookings` rejeita faixas longas com
        `DATE_RANGE_EXCEEDS_LIMIT`; concatena os resultados de todos os
        blocos.
        """
        if tipo not in CALENDAR_TYPES:
            raise AVAError(
                f"tipo de calendário desconhecido: {tipo!r} "
                f"(esperado um de {', '.join(CALENDAR_TYPES)})"
            )
        out = []
        for chunk_start, chunk_end in _month_ranges(start_date, end_date):
            out.extend(self._result(
                f"/calendar/{tipo}?start_date={chunk_start}&end_date={chunk_end}"
            ) or [])
        return out

    def tutorials(self):
        return self._result("/tutorials")

    def weblinks(self, uuid):
        """Resolve uma folha `content_type == "WEBLINK"` da árvore de
        `discipline()` (mesma família de `file()`/`page()`/`unit()`; leva o
        `uuid` da PRÓPRIA folha, não o da disciplina).

        Achado que o método anterior (`GET /weblinks/`, sem uuid) SEMPRE
        devolvia `NOT_FOUND` — nunca funcionou, nenhuma versão publicada
        tinha um `WEBLINK` pra testar contra. Cavando o clique de verdade nos
        chunks JS (`.client().get("/weblinks/".concat(e))`, `e` = uuid da
        folha clicada) achei o path certo; confirmado que a rota existe
        passando um uuid qualquer: o servidor responde `UNAUTHORIZED`
        (rejeita aquele id) em vez do `NOT_FOUND` de rota inexistente.
        Nenhuma das 3 disciplinas desta conta tem uma folha `WEBLINK` pra
        testar um 200 de verdade — ver `iter_leaves()`, que agora inclui
        esse tipo (e `LTI`) na lista de folhas."""
        return self._result(f"/weblinks/{uuid}")

    def sofia(self):
        """Plano de estudos LTI Sofia: `{uuid, name, url}` (a `url` é o
        launch LTI já autenticado, casa com `discipline()["uses_sofia_lti"]`)."""
        return self._result("/discipline/sofia")

    def me(self):
        """A identidade autenticada no Ser Connect (`/api/resources/auth/me`,
        achada numa varredura de rede — ver docstring do módulo):
        `{uuid, alias, avatar_id, key, super_user, permissions,
        student_email, impersonated, impersonated_by}`. `key` é a matrícula."""
        return self._result("/me", base=AUTH_BASE)

    def notices(self):
        """`/discipline/notifications` — o mural de avisos da disciplina atual
        (achado pedindo pra ler o item de menu "Avisos"/`notices` do SPA, que
        `nassau ava forum` NÃO cobre: é o quadro de recados do professor/
        mediador, não o fórum de discussão dos alunos). Cada item tem `title`,
        `body` (HTML), `publish_date`/`publish_end_date` e `kind`
        (`"reminder"` para lembretes de webaula, `None` para avisos comuns)."""
        return self._result("/discipline/notifications")

    def my_performance(self):
        """`/my-performance` (achado na 4ª rodada, ver docstring do módulo):
        detalhamento por atividade avaliativa (AV1/AV2/AOL...) da disciplina
        atual — nota própria, fórmula de composição da média e pendências
        ainda não entregues (`pendencies.items[*].total_remaining`). Distinto
        de `nassau notas` (que lê o portal, não o AVA): aqui o "nota" pode vir
        `None` quando a atividade ainda não foi corrigida."""
        return self._result("/my-performance")

    # --- fórum ---

    def threads(self, unit_uuid="general", search="", page=1, limit=10):
        """Tópicos do fórum (discussão entre alunos — não confundir com
        `notices()`, o mural de avisos do professor). `unit_uuid="general"` =
        fórum geral da disciplina; passe o uuid de uma unidade para o dela."""
        return self._result(
            f"/threads?unit_uuid={unit_uuid}&search={search}&page={page}&limit={limit}"
        )

    def thread(self, uuid):
        return self._result(f"/threads/{uuid}")

    def thread_replies(self, uuid):
        """Respostas do tópico, já aninhadas (`reply["replies"]` = sub-respostas)."""
        return self._result(f"/threads/{uuid}/replies")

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
    """Folhas de conteúdo (FILES/WEBLESSONS/PAGES/WEBLINK/LTI/TUTORIAL)
    achatadas, com a unidade pai.

    `PAGES` são "webaulas" — uma página com um link (geralmente pra gravação
    Spalla de uma aula ao vivo) em `page["body"]` (HTML); ver `AVA.page()`.
    `WEBLINK` é um link externo pra resolver com `AVA.weblinks(uuid)`; `LTI`
    é um lançamento LTI (mesmo esquema de `sofia()`, mas de outro provedor) —
    achados lendo o dispatcher de clique do SPA nos chunks JS
    (`["WEBLINK","LTI","FILES","PAGES","UNITS"].includes(content_type)`).
    `TUTORIAL` é um tipo à parte no mesmo dispatcher (`content_type ===
    "TUTORIAL"` abre `leaf["url"]` direto, sem resolver por uuid — achado
    cavando o comando `ava tutoriais`, que só lista `/tutorials` solto e não
    tinha pego que o MESMO tipo também aparece embutido na árvore de
    `discipline()`). Nenhuma das 4 disciplinas desta conta tem uma folha
    `WEBLINK`/`LTI`/`TUTORIAL` pra confirmar contra dado real, mas o código
    do app trata os quatro igual a `FILES`/`PAGES` — inclui-los aqui é
    seguro mesmo sem confirmação ao vivo.

    `WEBLESSONS` tem DUAS fontes na árvore de `discipline()`, achadas em
    momentos diferentes: dentro de `content` (mesmo tratamento de sempre,
    sem campos extras) e em `weblessonsContent` — um array separado por nó
    (achado só cavando a árvore inteira pedindo mais dado de `progress`/
    `teachers`; ficava invisível porque o walk original só descia por
    `content`/`organization`/`children`). Essa segunda fonte é a aula ao vivo
    de verdade: link do Teams em `url`, `start_date`, `status`
    (`SCHEDULED`/`INITIATED`) e `recording` (1 quando já é a gravação, não o
    aviso da aula futura) — por isso ganha campos extra que as `WEBLESSONS`
    de `content` não têm (ficam `None` lá). `ava_download.baixar_disciplina`
    só sabe baixar `FILES`/`PAGES`; `WEBLESSONS` sempre foi ignorado no
    download, então expor mais entradas dela não muda `ava baixar`.
    """
    out = []

    def emit(node, ct, unit):
        out.append({
            "type": ct,
            "uuid": node.get("uuid"),
            "name": node.get("name"),
            "unit_uuid": (unit or {}).get("uuid") if unit else None,
            "unit_name": (unit or {}).get("name") if unit else None,
            "url": node.get("url"),
            "start_date": node.get("start_date"),
            "status": node.get("status"),
            "recording": node.get("recording"),
        })

    def walk(node, unit=None):
        if isinstance(node, dict):
            ct = node.get("content_type")
            cur_unit = node if ct == "UNITS" else unit
            if ct in ("FILES", "WEBLESSONS", "PAGES", "WEBLINK", "LTI", "TUTORIAL"):
                emit(node, ct, unit)
            if isinstance(node.get("weblessonsContent"), list):
                for w in node["weblessonsContent"]:
                    emit(w, w.get("content_type", "WEBLESSONS"), cur_unit)
            for key in ("content", "organization", "children"):
                if isinstance(node.get(key), list):
                    for c in node[key]:
                        walk(c, cur_unit)
        elif isinstance(node, list):
            for c in node:
                walk(c, unit)

    walk(discipline)
    return out
