import json

import pytest

from nassaucli import postback
from tests.conftest import FakeClient, FakeResponse


def test_targets_finds_all_declaracoes(relatorios_html):
    ts = postback.targets(relatorios_html)
    textos = {t["texto"] for t in ts}
    assert "Histórico Acadêmico" in textos
    assert "Gerar Declaração de Vínculo" in textos
    assert "Gerar Declaração Responsável Financeiro" in textos
    # nenhum item DEPRECATED por padrão
    assert not any(t["deprecated"] for t in ts)


def test_encontrar_prioriza_match_exato_sobre_substring(relatorios_html):
    """"Vínculo" é substring de "Vínculo EAD" e "Vínculo EAD com polo" — sem
    prioridade a match exato, pedir o primeiro dispararia o errado."""
    exato = postback.encontrar(relatorios_html, "Gerar Declaração de Vínculo")
    assert len(exato) == 1
    assert exato[0]["texto"] == "Gerar Declaração de Vínculo"

    ead = postback.encontrar(relatorios_html, "Gerar Declaração de Vínculo EAD")
    assert len(ead) == 1
    assert ead[0]["texto"] == "Gerar Declaração de Vínculo EAD"
    assert ead[0]["target"] != exato[0]["target"]


def test_encontrar_tolera_acento_e_caixa(relatorios_html):
    candidatos = postback.encontrar(relatorios_html, "historico academico")
    assert candidatos
    assert candidatos[0]["texto"] == "Histórico Acadêmico"


def test_form_state_le_osvstate(relatorios_html):
    state = postback.form_state(relatorios_html)
    assert "__OSVSTATE" in state and state["__OSVSTATE"]


def test_targets_sem_alvo_e_ignorado(relatorios_html):
    # todo target tem "target" não-vazio; nenhum <a> sem mecanismo reconhecido
    # deveria aparecer na lista.
    for t in postback.targets(relatorios_html):
        assert t["target"]


# --- osajax()/parse_delta() — transporte AJAX achado numa varredura de rede
# com um Chrome real (playwright): ver docstring do módulo e de
# nassaucli/notificacoes.py. ---

ALVO_OSAJAX = {"texto": "Notificações",
               "target": "wt100$wt21$wt5$SatinUIFramework_wt56$block$wtLinkToggle",
               "arg": "", "mecanismo": "osajax", "oculto": False, "deprecated": False}


def test_osajax_monta_ts_ajax_e_headers_de_xhr():
    client = FakeClient(transcript=[FakeResponse(text="OsJSONUpdate({})")])
    state = {"__OSVSTATE": "s", "__VIEWSTATE": "v", "__VIEWSTATEGENERATOR": "g"}
    postback.osajax(client, "/Aluno/MeuCursoHome.aspx", state, ALVO_OSAJAX,
                    host="aluno.uninassau.edu.br", viewport=(1440, 900))
    method, path, kw = client.calls[0]
    assert method == "POST"
    assert path.startswith("/Aluno/MeuCursoHome.aspx?_ts=")
    data = kw["data"]
    assert data["__EVENTTARGET"] == ALVO_OSAJAX["target"]
    assert data["__AJAX"] == (
        "1440,900,wt100_wt21_wt5_SatinUIFramework_wt56_block_wtLinkToggle,0,0,0,0,0,0,"
    )
    assert kw["headers"]["X-Requested-With"] == "XMLHttpRequest"


_DELTA_REAL = (
    "<script>//<![CDATA[\n"
    "OsJSONUpdate({\"js\":[\"OsSetRequestInfo('a','b','c')\"]})"
    "//]]></script>"
    "<script>//<![CDATA[\n"
    "OsJSONUpdate("
    + json.dumps({"outers": {
        "wt100_wt21_wt5_SatinUIFramework_wt56_block_wtPopupShow": {
            "inner": "<div class=\"modalCard\">Sem Notificações</div>"
        }
    }})
    + ")//]]></script>"
)


def test_parse_delta_decodifica_o_chunk_com_outers():
    outers = postback.parse_delta(_DELTA_REAL)
    assert "Sem Notificações" in outers[
        "wt100_wt21_wt5_SatinUIFramework_wt56_block_wtPopupShow"
    ]


def test_parse_delta_raises_when_no_chunk_present():
    """Alvo que não é OsAjax de verdade: a página volta idêntica, sem nenhum
    chunk OsJSONUpdate — falha alta, não finge sucesso."""
    with pytest.raises(postback.PostbackError):
        postback.parse_delta("<html>página normal, sem nada de OsAjax aqui</html>")
