"""Enumeração e troca da disciplina "atual" no Portal (MeuCursoHome.aspx).

O AVA (Ser Connect) só expõe UMA disciplina por vez — a que a sessão do
OutSystems considera selecionada, carregada no cookie `ubiqua-discipline`.
Não há endpoint de listagem na API do AVA (`/disciplines`, `/courses`,
`/enrollments`... todos 404). A lista real vive no portal, no widget
`wtList_disciplinasAtual` de `/Aluno/MeuCursoHome.aspx`, e a troca é um
postback ASP.NET no botão "Sala de Aula Virtual" de cada linha.

Confirmado experimentalmente: o postback funciona como um submit de formulário
comum (`__EVENTTARGET` + os 5 hidden fields padrão), sem precisar replicar o
envelope AJAX do `OsAjax` do lado do cliente. A resposta, quando a disciplina
já começou, segue o redirect inteiro até `/Aluno/AVASerConnectSSO.aspx` e
`https://serconnect.sereducacional.com/home`, deixando os cookies `ubiqua-*`
já prontos — não é preciso (nem seguro) chamar `AVA.prime()` depois: ele
refaria o replay SAML e devolveria a disciplina "padrão" da sessão.

Também confirmado: disciplinas cuja "DATA DE INÍCIO" ainda não chegou têm o
botão renderizado mas o postback não navega a lugar nenhum (a página volta
para si mesma) — a sala virtual simplesmente ainda não abriu.
"""

import html as _html
import re
import time

from nassaucli import postback as postback_mod
from nassaucli import textmatch
from nassaucli.constants import HOST_ALUNO

MEU_CURSO_PATH = "/Aluno/MeuCursoHome.aspx"
LIST_MARKER = "wtList_disciplinasAtual"
BTN_CLASS = "btn-acessar-sala-virtual"
PAUSA_PADRAO = 0.8
MAX_PAGINAS = 8

_ANCHOR_BTN = re.compile(
    r'<a\b[^>]*class="' + re.escape(BTN_CLASS) + r'"[^>]*onclick="([^"]+)"[^>]*>', re.I
)
# Mesmo regex de postback.py — reusado de lá em vez de duplicado.
_OSAJAX = postback_mod._OSAJAX
_CTL = re.compile(re.escape(LIST_MARKER) + r"_(ctl\d+)_")
_DATA_INICIO = re.compile(r"DATA DE IN[ÍI]CIO\s*(\d{2}/\d{2}/\d{4})", re.I)
_PROFESSOR = re.compile(r"Professor\s*\(a\)\s*:\s*([^\n]+?)\s*(?:Sala de Aula|$)", re.I)
_PAGE_LINK = re.compile(
    r'<a\b[^>]*class="ListNavigation_PageNumber"[^>]*onclick="([^"]+)"[^>]*>\s*(\d+)\s*</a>',
    re.I,
)
# Rótulo de cada "BoxPeriodo" na timeline da home (ex.: "2026.2"); usado por
# `periodos()`/`trocar_periodo()` — ver docstring de `trocar_periodo`.
_PERIODO_LABEL = re.compile(r"^\d{4}\.\d$")


class DisciplinaError(RuntimeError):
    pass


def _form_state(html):
    """Todos os hidden inputs do form MeuCursoHome, prontos para reenvio.

    Fina camada sobre `postback.form_state` (mecanismo genérico, extraído
    daqui) só para manter a mensagem de erro específica desta tela.
    """
    try:
        return postback_mod.form_state(html, path=MEU_CURSO_PATH)
    except postback_mod.PostbackError as exc:
        raise DisciplinaError(str(exc)) from exc


# Re-exportado: `ava.py` e `commands/ava_cmds.py` chamam `disc_mod.combina(...)`.
combina = textmatch.combina


def _row_spans(html):
    """Fatia a página pelos tokens `..._ctlNN_...` de cada linha da lista."""
    ordem, pos = [], {}
    for m in _CTL.finditer(html):
        ctl = m.group(1)
        if ctl not in pos:
            # `m.start()` costuma cair no MEIO de um atributo id="..."; recuar
            # até o `<` de abertura da tag evita capturar HTML quebrado.
            tag_start = html.rfind("<", 0, m.start())
            pos[ctl] = tag_start if tag_start != -1 else m.start()
            ordem.append(ctl)
    spans = {}
    for i, ctl in enumerate(ordem):
        fim = pos[ordem[i + 1]] if i + 1 < len(ordem) else len(html)
        spans[ctl] = (pos[ctl], fim)
    return spans


def _row_name(bruto_texto):
    """Nome da disciplina a partir do texto visível bruto da linha.

    O rótulo "Não informado" (de um campo de nota/frequência ainda vazio)
    sempre precede o nome no texto renderizado — usa-lo como âncora evita
    pegar restos de HTML/atributos que sobraram do recorte da linha.
    """
    texto = bruto_texto
    idx = texto.rfind("Não informado")
    if idx != -1:
        texto = texto[idx + len("Não informado"):]
    partes = [p.strip() for p in texto.split("Professor") if p.strip()]
    if partes:
        return partes[0]
    return texto.strip()[:120]


def parse_rows(html, *, bruto=False):
    """Linhas de `wtList_disciplinasAtual`: nome, professor, data de início,
    e o widget alvo do postback (`widget_name` = `__EVENTTARGET`).

    `bruto=True` também inclui `row["bruto"]`: o texto visível normalizado da
    linha inteira (já calculado aqui, normalmente descartado) — é dele que
    `notas.py` extrai as avaliações, sem duplicar o corte por `_row_spans`.
    """
    spans = _row_spans(html)
    rows = []
    for m in _ANCHOR_BTN.finditer(html):
        onclick = _html.unescape(m.group(1))
        oa = _OSAJAX.search(onclick)
        if not oa:
            continue
        widget_id, widget_name = oa.group(1), oa.group(2)
        ctl_m = _CTL.search(widget_id)
        ctl = ctl_m.group(1) if ctl_m else None
        ini, fim = spans.get(ctl, (max(0, m.start() - 2000), m.start()))
        bruto_html = html[ini:fim]
        bruto_texto = re.sub(
            r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", bruto_html))
        ).strip()
        data_m = _DATA_INICIO.search(bruto_texto)
        prof_m = _PROFESSOR.search(bruto_texto)
        row = {
            "nome": _row_name(bruto_texto),
            "professor": prof_m.group(1).strip() if prof_m else None,
            "data_inicio": data_m.group(1) if data_m else None,
            "ctl": ctl,
            "widget_name": widget_name,
        }
        if bruto:
            row["bruto"] = bruto_texto
        rows.append(row)
    return rows


def _page_links(html):
    """Links numéricos de paginação ('1 2 ...') como alvos de postback."""
    out = []
    for m in _PAGE_LINK.finditer(html):
        onclick = _html.unescape(m.group(1))
        oa = _OSAJAX.search(onclick)
        if oa:
            out.append({"pagina": int(m.group(2)), "widget_name": oa.group(2)})
    return out


def _current_page(html):
    """Número da página atualmente renderizada (o widget lembra a última
    página vista na sessão — uma nova visita a MeuCursoHome.aspx pode não
    começar na página 1)."""
    m = re.search(r'class="ListNavigation_CurrentPageNumber"[^>]*>\s*(\d+)\s*<', html)
    return int(m.group(1)) if m else 1


def postback(portal, state, widget_name, event_argument="", timeout=90):
    """POST no form de MeuCursoHome.aspx com __EVENTTARGET apontando o widget.

    Confirmado por teste manual: um submit comum (sem envelope AJAX do
    `OsAjax`, sem `X-Requested-With`) já é suficiente — o servidor trata
    como um postback ASP.NET normal e segue o redirect inteiro quando a
    disciplina está acessível. Delega a `postback.submit` com
    `estado="minimo"` para reenviar exatamente os mesmos 5 campos deste
    payload já provado (nada de hidden inputs extras).
    """
    alvo = {"target": widget_name, "arg": event_argument}
    return postback_mod.submit(portal, MEU_CURSO_PATH, state, alvo,
                               host=HOST_ALUNO, estado="minimo", timeout=timeout)


def _rebobinar_pagina_1(portal, html, pausa):
    """Volta para a página 1 da lista, se o widget lembrar de uma visita
    anterior a outra página (o estado de paginação é preso à sessão)."""
    pagina_atual = _current_page(html)
    if pagina_atual <= 1:
        return html, 1
    for l in _page_links(html):
        if l["pagina"] == 1:
            time.sleep(pausa)
            html = postback(portal, _form_state(html), l["widget_name"]).text
            return html, _current_page(html)
    return html, pagina_atual  # sem link p/ página 1 (raro); segue do que tem


def _iter_paginas(portal, html, pagina, max_paginas, pausa):
    """Passeia as páginas de `wtList_disciplinasAtual` a partir de
    `(html, pagina)`, devolvendo `(pagina, html, state)` pra cada uma —
    `state` é o form_state JÁ CALCULADO daquela página, pronto pro postback
    que o chamador precisar disparar (ex.: `selecionar` clicando o botão de
    uma disciplina achada nela).

    `_form_state(html)` é calculado no INÍCIO de cada iteração, mesmo na
    última página (onde não vai ser usado pra avançar) — preserva o
    comportamento de hoje de levantar `DisciplinaError` se `__OSVSTATE`
    sumir mesmo na última página, em vez de terminar em silêncio.

    Para quando não há próxima página, quando `max_paginas` é atingido, ou
    quando o marcador da lista some depois de um postback (sessão caiu no
    meio do passeio) — este último caso ANTES só existia em `listar`;
    unificado aqui, passa a valer também pra `selecionar` (que hoje, sem
    ele, deixaria a proxima iteração falhar com o erro genérico de
    `_form_state` em vez de terminar a busca de forma limpa — comportamento
    verificado como não coberto por nenhum teste existente).
    """
    while True:
        state = _form_state(html)
        yield pagina, html, state
        links = _page_links(html)
        prox = next((l for l in links if l["pagina"] == pagina + 1), None)
        if not prox or pagina >= max_paginas:
            return
        time.sleep(pausa)
        html = postback(portal, state, prox["widget_name"]).text
        if LIST_MARKER not in html:
            return
        pagina += 1


def listar(portal, max_paginas=MAX_PAGINAS, pausa=PAUSA_PADRAO, *, bruto=False, html=None):
    """Todas as disciplinas do semestre, percorrendo a paginação da lista.

    `html`, se passado, é usado como ponto de partida em vez de um novo GET
    em `MEU_CURSO_PATH` — usado por `notas.coletar(..., periodo=...)` depois
    de trocar o período letivo selecionado na timeline da home (o resultado
    do postback JÁ É o HTML da lista no período novo; refazer o GET voltaria
    pro período "atual" da sessão).
    """
    if html is None:
        html = portal.get(MEU_CURSO_PATH, host=HOST_ALUNO, timeout=90).text
    if LIST_MARKER not in html:
        raise DisciplinaError(
            f"{MEU_CURSO_PATH} não trouxe a lista de disciplinas "
            f"({LIST_MARKER} ausente). Sessão caiu? Rode `nassau login`."
        )
    html, pagina = _rebobinar_pagina_1(portal, html, pausa)
    out, vistos = [], set()
    for pagina, pg_html, _state in _iter_paginas(portal, html, pagina, max_paginas, pausa):
        for row in parse_rows(pg_html, bruto=bruto):
            chave = textmatch.norm(row["nome"])
            if chave in vistos:
                continue
            vistos.add(chave)
            row["pagina"] = pagina
            out.append(row)
    return out


def selecionar(portal, nome, max_paginas=MAX_PAGINAS, pausa=PAUSA_PADRAO):
    """Dispara o postback do botão "Sala de Aula Virtual" da disciplina `nome`.

    Devolve um dict com o resultado; NÃO decide sozinho se a troca deu certo
    (isso cabe a quem sabe comparar com o AVA — ver `ava.AVA.trocar_disciplina`
    em `nassaucli/ava.py`). Aqui só reportamos o que o portal respondeu.
    """
    html = portal.get(MEU_CURSO_PATH, host=HOST_ALUNO, timeout=90).text
    if LIST_MARKER not in html:
        raise DisciplinaError(
            f"{MEU_CURSO_PATH} não trouxe a lista de disciplinas. "
            "Sessão caiu? Rode `nassau login`."
        )
    html, pagina = _rebobinar_pagina_1(portal, html, pausa)
    for pagina, pg_html, state in _iter_paginas(portal, html, pagina, max_paginas, pausa):
        for row in parse_rows(pg_html):
            if combina(row["nome"], nome):
                r = postback(portal, state, row["widget_name"])
                final = str(getattr(r, "url", "") or "")
                navegou = "serconnect.sereducacional.com" in final
                return {"linha": row, "http": r.status_code, "url_final": final,
                        "navegou_para_ava": navegou}
    raise DisciplinaError(f"Disciplina não encontrada na lista do portal: {nome!r}")


def _periodos_de(html):
    """Rótulos de período da timeline (`BoxPeriodo`) presentes no HTML já
    carregado, na ordem em que aparecem, sem repetir."""
    vistos, out = set(), []
    for t in postback_mod.targets(html):
        if _PERIODO_LABEL.fullmatch(t["texto"]) and t["texto"] not in vistos:
            vistos.add(t["texto"])
            out.append(t)
    return out


def periodos(portal):
    """Períodos letivos que aparecem na timeline da home (mais antigo →
    mais novo), incluindo períodos futuros sem disciplinas ainda."""
    html = portal.get(MEU_CURSO_PATH, host=HOST_ALUNO, timeout=90).text
    return [t["texto"] for t in _periodos_de(html)]


def trocar_periodo(portal, periodo):
    """Troca o período letivo selecionado na timeline (`wtDivTimeLine`) e
    devolve o HTML de `MEU_CURSO_PATH` já renderizado nesse período — pronto
    para `listar(html=...)`/`parse_rows`, sem precisar de um novo GET (que
    voltaria pro período "atual" da sessão).

    A timeline é a mesma página `MeuCursoHome.aspx`; trocar de período troca
    os cards de disciplina exibidos, o mesmo widget que `listar`/`notas`
    já leem — por isso não precisa de nenhum parsing novo, só um postback a
    mais antes de delegar pro fluxo existente.
    """
    html = portal.get(MEU_CURSO_PATH, host=HOST_ALUNO, timeout=90).text
    candidatos = [t for t in _periodos_de(html) if t["texto"] == periodo]
    if not candidatos:
        disponiveis = ", ".join(t["texto"] for t in _periodos_de(html)) or "nenhum"
        raise DisciplinaError(
            f"Período {periodo!r} não está na timeline da home "
            f"(disponíveis: {disponiveis})."
        )
    alvo = candidatos[0]
    resp = postback(portal, _form_state(html), alvo["target"], alvo["arg"] or "")
    return resp.text
