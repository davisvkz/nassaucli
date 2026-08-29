"""`notificacoes.listar`/`contagem`/`sino` — ver docstring de
nassaucli/notificacoes.py (achado numa varredura de rede com playwright)."""

import json
import os

import pytest

from nassaucli import notificacoes as notif_mod
from nassaucli import postback
from tests.conftest import FakeClient, FakeResponse

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def _read(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as fh:
        return fh.read()


VAZIO = _read("notificacoes_vazio.html")
COM_ITENS = _read("notificacoes_com_itens.html")


def test_listar_vazio_descarta_o_placeholder():
    assert notif_mod.listar(None, html=VAZIO) == []


def test_contagem_vazio_e_zero():
    assert notif_mod.contagem(None, html=VAZIO) == 0


def test_listar_com_itens_tem_cabecalho_limpo():
    itens = notif_mod.listar(None, html=COM_ITENS)
    assert len(itens) == 2
    # o cabeçalho "Data"/"Status" não pode vir poluído pelo JS de
    # RichWidgets_List_SortColumn embutido no <th> (ver docstring do módulo).
    assert set(itens[0]) == {"col0", "Notificações", "Data", "Status"}
    assert itens[0]["Notificações"] == "Renovação de matrícula disponível"
    assert itens[0]["Data"] == "28/08/2026"
    assert itens[0]["Status"] == "Não lida"


def test_contagem_com_itens():
    assert notif_mod.contagem(None, html=COM_ITENS) == 2


def test_listar_raises_when_table_missing():
    with pytest.raises(notif_mod.NotificacaoError):
        notif_mod.listar(None, html="<html>sem tabela nenhuma</html>")


# --- sino() — prova viva do transporte OsAjax (postback.osajax/parse_delta) ---

_MENU_HTML = """
<html><body>
<form>
<input type="hidden" name="__OSVSTATE" value="s1">
<input type="hidden" name="__VIEWSTATE" value="v1">
<input type="hidden" name="__VIEWSTATEGENERATOR" value="g1">
<a onclick="OsAjax(event,'x','wt100$wt21$wt5$SatinUIFramework_wt56$block$wtLinkToggle')">
Notificações</a>
</form>
</body></html>
"""

_DELTA_COM_PAINEL = (
    "<script>OsJSONUpdate("
    + json.dumps({"outers": {
        "wt100_wt21_wt5_SatinUIFramework_wt56_block_wtPopupShow": {
            "inner": "<div>Sem Notificações. Ainda não há notificações!</div>"
        }
    }})
    + ")</script>"
)


def test_sino_devolve_o_texto_do_painel():
    client = FakeClient(transcript=[FakeResponse(text=_MENU_HTML),
                                    FakeResponse(text=_DELTA_COM_PAINEL)])
    assert "Sem Notificações" in notif_mod.sino(client)


def test_sino_raises_when_no_target_found():
    client = FakeClient(transcript=[FakeResponse(text="<html>sem link nenhum</html>")])
    with pytest.raises(notif_mod.NotificacaoError):
        notif_mod.sino(client)


def test_sino_tries_next_candidate_when_first_delta_has_no_panel(monkeypatch):
    """2 candidatos "Notificações" (osajax); o primeiro devolve um delta sem
    painel de verdade — sino() precisa tentar o segundo."""
    html = _MENU_HTML.replace(
        "</form>",
        '<a onclick="OsAjax(event,\'x\',\'wt100$wt21$wt5$SatinUIFramework_wt102$block$wt11\')">'
        "Notificações</a></form>",
    )
    delta_sem_painel = "<script>OsJSONUpdate(" + json.dumps({"outers": {}}) + ")</script>"
    client = FakeClient(transcript=[
        FakeResponse(text=html),
        FakeResponse(text=delta_sem_painel),
        FakeResponse(text=_DELTA_COM_PAINEL),
    ])
    assert "Sem Notificações" in notif_mod.sino(client)


def test_encontrar_ordem_de_documento_e_estavel():
    """Confirma a premissa que `sino()` usa: `postback.encontrar` preserva a
    ordem de aparição no HTML para candidatos igualmente visíveis."""
    html = _MENU_HTML.replace(
        "</form>",
        '<a onclick="OsAjax(event,\'x\',\'wt100$wt21$wt5$SatinUIFramework_wt102$block$wt11\')">'
        "Notificações</a></form>",
    )
    candidatos = postback.encontrar(html, "Notificações", mecanismo="osajax")
    assert [c["target"] for c in candidatos] == [
        "wt100$wt21$wt5$SatinUIFramework_wt56$block$wtLinkToggle",
        "wt100$wt21$wt5$SatinUIFramework_wt102$block$wt11",
    ]
