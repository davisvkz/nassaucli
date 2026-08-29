"""Mecanismo genérico de postback ASP.NET/OutSystems.

Generalizado a partir do que `disciplinas.py` provou funcionar para o botão
"Sala de Aula Virtual" de `MeuCursoHome.aspx`: um submit de formulário comum
(`__EVENTTARGET` + os hidden fields padrão) já é suficiente — **não é preciso
replicar o envelope AJAX do `OsAjax` do lado do cliente**, mesmo quando o
`onclick` do link é um `OsAjax(...)` em vez de um `__doPostBack(...)`. Os dois
mecanismos convergem para o mesmo `__EVENTTARGET` no servidor.

Como os ids de widget (`wt59$wtMainContent$wt119`, `wt100$wt21$wtMenu$wt9$...`)
são gerados pelo container OutSystems e mudam entre deploys, nenhum código
deste projeto deve hardcodar um desses ids: o alvo é sempre resolvido pelo
TEXTO do link, lido do HTML da página no momento da chamada (ver `encontrar`).

**Exceção confirmada por varredura de rede** (playwright + chromium real, ver
`notificacoes.py`): alguns widgets (o sino de notificações, por exemplo) só
respondem se o request replicar de fato o envelope AJAX do `OsAjax` — um
`submit()` comum devolve a página idêntica, sem efeito. O que faltava não era
o `__EVENTTARGET` (esse já estava certo), e sim três coisas capturadas ao vivo
do navegador: a query string `?_ts=<epoch_ms>`, o campo `__AJAX` (largura,
altura, id do alvo com `$`→`_`, e zeros) e o header `X-Requested-With:
XMLHttpRequest`. Isso é o que `osajax()`/`parse_delta()` abaixo fazem — sem
hardcodar nenhum id, só o mecanismo de transporte que faltava.
"""

import html as _html
import json
import re
import time

from nassaucli import textmatch
from nassaucli.extract import clean_text

_HIDDEN_INPUT = re.compile(r'<input\b[^>]*type="hidden"[^>]*>', re.I)
_NAME = re.compile(r'name="([^"]+)"')
_VALUE = re.compile(r'value="([^"]*)"')

_ANCHOR = re.compile(r"<a\b([^>]*)>(.*?)</a>", re.I | re.S)
_HREF = re.compile(r'href="([^"]*)"', re.I)
_ONCLICK = re.compile(r'onclick="([^"]*)"', re.I)
_STYLE = re.compile(r'style="([^"]*)"', re.I)
_DOPOSTBACK = re.compile(r"__doPostBack\(\s*'([^']*)'\s*,\s*'([^']*)'\s*\)")
_OSAJAX = re.compile(r"OsAjax\([^,]+,\s*'([^']*)',\s*'([^']*)'")


class PostbackError(RuntimeError):
    pass


def form_state(html, *, path=""):
    """Todos os hidden inputs do form, prontos para reenvio."""
    state = {}
    for m in _HIDDEN_INPUT.finditer(html):
        tag = m.group(0)
        name = _NAME.search(tag)
        if not name:
            continue
        value = _VALUE.search(tag)
        state[name.group(1)] = _html.unescape(value.group(1)) if value else ""
    if "__OSVSTATE" not in state:
        raise PostbackError(
            f"{path or 'a página'} não trouxe __OSVSTATE (sessão caiu?). "
            "Rode `nassau login`."
        )
    return state


def targets(html, *, incluir_deprecated=False):
    """Todo <a> clicável por postback, resolvido por TEXTO.

    Devolve uma lista de dicts:
    {texto, target, arg, mecanismo, oculto, deprecated}
    """
    out = []
    for m in _ANCHOR.finditer(html):
        attrs, inner = m.group(1), m.group(2)
        texto = clean_text(inner)
        if not texto:
            continue

        target = arg = mecanismo = None
        href = _HREF.search(attrs)
        onclick = _ONCLICK.search(attrs)
        href_val = _html.unescape(href.group(1)) if href else ""
        onclick_val = _html.unescape(onclick.group(1)) if onclick else ""

        dp = _DOPOSTBACK.search(href_val) or _DOPOSTBACK.search(onclick_val)
        if dp:
            target, arg, mecanismo = dp.group(1), dp.group(2), "dopostback"
        else:
            oa = _OSAJAX.search(onclick_val)
            if oa:
                target, arg, mecanismo = oa.group(2), "", "osajax"

        if target is None:
            continue

        style = _STYLE.search(attrs)
        oculto = bool(style and "display:none" in style.group(1).replace(" ", ""))
        deprecated = "deprecated" in texto.lower()
        if deprecated and not incluir_deprecated:
            continue

        out.append({
            "texto": texto,
            "target": target,
            "arg": arg,
            "mecanismo": mecanismo,
            "oculto": oculto,
            "deprecated": deprecated,
        })
    return out


def encontrar(html, rotulo, *, mecanismo=None, incluir_deprecated=False):
    """Candidatos cujo texto casa com `rotulo`, visíveis primeiro.

    Prioriza casamento EXATO (após normalizar acento/caixa) sobre o
    `textmatch.combina` tolerante a substring: rótulos como "Gerar Declaração
    de Vínculo" são substring de "Gerar Declaração de Vínculo EAD" — sem essa
    prioridade, pedir o primeiro poderia disparar por engano o segundo.
    """
    todos = [
        t for t in targets(html, incluir_deprecated=incluir_deprecated)
        if mecanismo is None or t["mecanismo"] == mecanismo
    ]
    exatos = [t for t in todos if textmatch.norm(t["texto"]) == textmatch.norm(rotulo)]
    candidatos = exatos if exatos else [t for t in todos if textmatch.combina(t["texto"], rotulo)]
    candidatos.sort(key=lambda t: t["oculto"])
    return candidatos


def submit(portal, path, state, alvo, *, host=None, estado="completo",
           event_argument=None, timeout=90):
    """POST no form de `path` com __EVENTTARGET = alvo['target'].

    `estado="minimo"` manda só os 5 campos padrão (comportamento provado por
    `disciplinas.postback`); `estado="completo"` reenvia todos os hidden
    inputs coletados por `form_state` (mais seguro para forms desconhecidos).
    """
    arg = event_argument if event_argument is not None else (alvo.get("arg") or "")
    if estado == "minimo":
        data = {
            "__EVENTTARGET": alvo["target"],
            "__EVENTARGUMENT": arg,
            "__OSVSTATE": state.get("__OSVSTATE", ""),
            "__VIEWSTATE": state.get("__VIEWSTATE", ""),
            "__VIEWSTATEGENERATOR": state.get("__VIEWSTATEGENERATOR", ""),
        }
    else:
        data = dict(state)
        data["__EVENTTARGET"] = alvo["target"]
        data["__EVENTARGUMENT"] = arg
    headers = {"Referer": f"https://{host}{path}"} if host else {}
    return portal.post(path, host=host, data=data, headers=headers, timeout=timeout)


def osajax(portal, path, state, alvo, *, host=None, viewport=(1440, 900), timeout=90):
    """Dispara `alvo` replicando o envelope AJAX do `OsAjax` do navegador.

    Use quando `submit()` devolver a página idêntica (heurística `resolveu`
    falsa) para um alvo `mecanismo == "osajax"`: alguns widgets (confirmado
    ao vivo para o sino de notificações) só respondem a este transporte.
    Os três ingredientes que faltam em `submit()` — todos capturados de uma
    sessão de navegador real, nenhum hardcoded — são:
    - a query string `?_ts=<epoch_ms>` no path;
    - o campo de form `__AJAX = "<largura>,<altura>,<id_do_alvo>,0,0,0,0,0,0,"`
      (id = `alvo["target"]` com `$` trocado por `_`, do jeito que o widget
      real aparece no DOM);
    - o header `X-Requested-With: XMLHttpRequest` (+ `Accept` de XHR).
    A resposta não é a página — é uma sequência de chunks `OsJSONUpdate({...})`
    que `parse_delta()` decodifica.
    """
    arg = alvo.get("arg") or ""
    data = dict(state)
    data["__EVENTTARGET"] = alvo["target"]
    data["__EVENTARGUMENT"] = arg
    largura, altura = viewport
    alvo_id = alvo["target"].replace("$", "_")
    data["__AJAX"] = f"{largura},{altura},{alvo_id},0,0,0,0,0,0,"
    ts_path = f"{path}?_ts={int(time.time() * 1000)}"
    headers = {
        "X-Requested-With": "XMLHttpRequest",
        "Accept": "text/plain, */*; q=0.01",
    }
    if host:
        headers["Referer"] = f"https://{host}{path}"
    return portal.post(ts_path, host=host, data=data, headers=headers, timeout=timeout)


def parse_delta(texto):
    """Decodifica a resposta de `osajax()`: uma sequência de chunks
    `OsJSONUpdate({...})`, devolvendo `{widget_id: html_interno}` a partir de
    todo `outers` encontrado em qualquer chunk.

    Levanta `PostbackError` se nenhum chunk `OsJSONUpdate` aparecer — sinal de
    que o alvo não é mesmo um widget OsAjax (falha alta, não finge sucesso).
    """
    decoder = json.JSONDecoder()
    outers = {}
    achou_chunk = False
    for m in re.finditer(r"OsJSONUpdate\(", texto):
        inicio = m.end()
        try:
            payload, _fim = decoder.raw_decode(texto, inicio)
        except ValueError:
            continue
        achou_chunk = True
        for widget_id, corpo in (payload.get("outers") or {}).items():
            inner = corpo.get("inner") if isinstance(corpo, dict) else None
            if inner is not None:
                outers[widget_id] = inner
    if not achou_chunk:
        raise PostbackError(
            "Resposta não trouxe nenhum chunk OsJSONUpdate — o alvo pode não "
            "ser um widget OsAjax de verdade."
        )
    return outers


def resolveu(resp, path):
    """Heurística de "o postback levou a algum lugar" (não voltou pra si mesmo)."""
    ct = (resp.headers.get("content-type") or "").lower()
    if "text/html" not in ct:
        return True
    cd = (resp.headers.get("content-disposition") or "").lower()
    if "attachment" in cd:
        return True
    body = resp.content[:8] if hasattr(resp, "content") else b""
    if body.startswith(b"%PDF-"):
        return True
    final = str(getattr(resp, "url", "") or "")
    if final and path not in final:
        return True
    return False


def clicar(portal, path, html, rotulo, *, host=None, mutante=False,
           incluir_deprecated=False, timeout=90):
    """Resolve `rotulo` no HTML já obtido e dispara o postback.

    Para ações de LEITURA (mutante=False), tenta os candidatos em ordem até
    um resolver, re-parseando `form_state` a cada tentativa (o __OSVSTATE é
    preso à página renderizada). Para ações MUTANTES, exige exatamente um
    candidato após o ranking — ambíguo é erro, nunca tentativa às cegas.
    """
    candidatos = encontrar(html, rotulo, incluir_deprecated=incluir_deprecated)
    if not candidatos:
        raise PostbackError(f"Nenhum link encontrado para {rotulo!r} em {path}.")

    if mutante:
        if len(candidatos) > 1:
            raise PostbackError(
                f"{rotulo!r} tem {len(candidatos)} candidatos ambíguos em {path}; "
                "ação mutante não é disparada às cegas."
            )
        alvo = candidatos[0]
        state = form_state(html, path=path)
        resp = submit(portal, path, state, alvo, host=host, timeout=timeout)
        return {"resp": resp, "alvo": alvo, "tentativas": 1, "candidatos": candidatos}

    html_atual = html
    for i, alvo in enumerate(candidatos, start=1):
        state = form_state(html_atual, path=path)
        resp = submit(portal, path, state, alvo, host=host, timeout=timeout)
        if resolveu(resp, path):
            return {"resp": resp, "alvo": alvo, "tentativas": i, "candidatos": candidatos}
        html_atual = resp.text
    raise PostbackError(
        f"Nenhum dos {len(candidatos)} candidatos para {rotulo!r} navegou para fora de {path}."
    )
