"""Notificações do portal (`/aluno/NotificacoesBoaAcademicoFront.aspx`) e o
sino da home (`MeuCursoHome.aspx`), achados numa varredura de rede com um
Chrome real (playwright): `menu.py`/README afirmavam que o sino era "AJAX
puro, inalcançável" — verificado ao vivo que isso estava ERRADO. O widget
testado na época (`…SatinUIFramework_wt102$block$wt11`) não é o sino de
verdade; o sino é `…SatinUIFramework_wt56$block$wtLinkToggle` (ação
OutSystems `SinoV2.ToggleShowPopup`), e o que faltava não era o alvo — era o
transporte: um `submit()` comum não é suficiente, é preciso replicar o
envelope AJAX do `OsAjax` (ver `postback.osajax`/`postback.parse_delta`).

Dentro do popup do sino há o link "Todas as notificações", que leva à tela
GET normal `NotificacoesBoaAcademicoFront.aspx` — daí `listar()`/`contagem()`
não precisarem de nenhum truque, só de `extract.tables()` com uma limpeza de
cabeçalho: o HTML real tem `<script>` embutido dentro de cada `<th>` de coluna
ordenável (`RichWidgets_List_SortColumn(...)`), e como `extract._clean` só
remove TAGS (não o conteúdo de `<script>`), esse JS vaza pro texto do
cabeçalho — `_limpar_cabecalho` corta tudo a partir do marcador `lnkSort`.

Nesta conta a lista vem sempre vazia ("Não há notificações para exibir" / "0
registros") — **vazio é sucesso, não erro**, no mesmo espírito de
`estagios.processos()`.

Os filtros Todos/Não Lidas/Lidas do topo da tela existem como postback, mas
ficam FORA de escopo: com 0 registros nesta conta não há como verificar que
filtram de verdade. "Marcar todas como lidas" é mutante e também não entra.
"""

import re

from nassaucli import extract, postback
from nassaucli.constants import HOST_ALUNO

NOTIFICACOES_PATH = "/aluno/NotificacoesBoaAcademicoFront.aspx"
MENU_PATH = "/Aluno/MeuCursoHome.aspx"

_TABLE = re.compile(
    r'<table\b[^>]*id="[^"]*wtNotificacaoPortalTable"[^>]*>.*?</table>', re.S
)
_REGISTROS = re.compile(r"(\d+)\s*registros")
_PLACEHOLDER = "Não há notificações para exibir"


class NotificacaoError(RuntimeError):
    pass


def _html_atual(portal):
    return portal.get(
        NOTIFICACOES_PATH, host=HOST_ALUNO, params={"isAlunoAtivo": "True"}, timeout=90
    ).text


def _limpar_cabecalho(texto):
    """Corta o JS de `RichWidgets_List_SortColumn(...)` que vaza pro texto do
    <th> (ver docstring do módulo) — sobra só o rótulo real da coluna."""
    idx = texto.find("lnkSort")
    return (texto[:idx] if idx != -1 else texto).strip()


def listar(portal, html=None):
    """Notificações da tela dedicada (linha vazia == lista vazia, não erro)."""
    if html is None:
        html = _html_atual(portal)
    m = _TABLE.search(html)
    if not m:
        raise NotificacaoError(
            'Tabela de notificações não encontrada em '
            f"{NOTIFICACOES_PATH} (o portal pode ter mudado)."
        )
    tabela = extract.tables(m.group(0))
    if not tabela:
        return []
    headers = [_limpar_cabecalho(h) for h in tabela[0]["headers"]]
    out = []
    for linha in tabela[0]["rows"]:
        valores = [v for v in linha.values() if v]
        if len(valores) == 1 and _PLACEHOLDER in valores[0]:
            continue
        # `dict_from_row` já usou os headers crus como chave; remonta com os
        # limpos, na mesma ordem posicional.
        crus = list(linha.keys())
        limpo = {}
        for i, valor in enumerate(linha.values()):
            chave = headers[i] if i < len(headers) and headers[i] else crus[i]
            limpo[chave] = valor
        out.append(limpo)
    return out


def contagem(portal, html=None):
    """O "N registros" do rodapé da tabela."""
    if html is None:
        html = _html_atual(portal)
    m = _REGISTROS.search(html)
    if not m:
        raise NotificacaoError(f"Rodapé de registros não encontrado em {NOTIFICACOES_PATH}.")
    return int(m.group(1))


def sino(portal):
    """Abre o popup do sino via `postback.osajax()` e devolve o texto visível
    do painel — prova viva do transporte OsAjax novo (ver docstring do
    módulo). Tenta os candidatos "Notificações" na ordem em que aparecem no
    HTML (visíveis primeiro, o sino de verdade vem antes do widget morto que
    o negativo antigo testava por engano); aceita o primeiro cujo delta
    realmente traga o painel."""
    html = portal.get(MENU_PATH, host=HOST_ALUNO, timeout=90).text
    candidatos = postback.encontrar(html, "Notificações", mecanismo="osajax")
    if not candidatos:
        raise NotificacaoError('Nenhum alvo "Notificações" encontrado em MeuCursoHome.aspx.')

    state = postback.form_state(html, path=MENU_PATH)
    erros = []
    for alvo in candidatos:
        resp = postback.osajax(portal, MENU_PATH, state, alvo, host=HOST_ALUNO)
        try:
            outers = postback.parse_delta(resp.text)
        except postback.PostbackError as exc:
            erros.append(str(exc))
            continue
        painel = next((v for v in outers.values() if "otifica" in v), None)
        if painel:
            return extract.clean_text(painel)
    raise NotificacaoError(
        "Nenhum candidato \"Notificações\" devolveu o painel esperado: " + "; ".join(erros)
    )
