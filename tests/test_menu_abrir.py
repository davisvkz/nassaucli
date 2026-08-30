"""`menu.abrir`: exige --confirmar para itens MUTANTES, e devolve payloads
estruturalmente diferentes (download vs. extração HTML) dependendo da
resposta do postback."""

import pytest

from nassaucli import menu as menu_mod
from tests.conftest import FakeClient, FakeResponse

HOME_COM_MEUS_DOCUMENTOS = """
<html><body>
<form>
<input type="hidden" name="__OSVSTATE" value="s1">
<a onclick="__doPostBack('wt1','')">Meus documentos</a>
<a onclick="__doPostBack('wt2','')">Abrir Chamado</a>
</form>
</body></html>
"""


def test_abrir_mutante_sem_confirmar_levanta_acao_nao_confirmada():
    client = FakeClient(transcript=[FakeResponse(text=HOME_COM_MEUS_DOCUMENTOS)])
    with pytest.raises(menu_mod.AcaoNaoConfirmada):
        menu_mod.abrir(client, "Abrir Chamado", confirmar=False)


def test_abrir_leitura_extraction_when_not_a_download():
    resp_html = FakeResponse(
        text="<title>Meus documentos</title><p>Olá</p>",
        headers={"content-type": "text/html"},
        url="https://x/destino",
    )
    client = FakeClient(transcript=[FakeResponse(text=HOME_COM_MEUS_DOCUMENTOS), resp_html])
    info = menu_mod.abrir(client, "Meus documentos", confirmar=False)
    assert info["tipo"] == "html"
    assert info["url_final"] == "https://x/destino"
    assert info["title"] == "Meus documentos"


def test_abrir_download_when_response_is_a_file(tmp_path):
    resp_pdf = FakeResponse(headers={"content-type": "application/pdf"}, content=b"%PDF-1.4")
    client = FakeClient(transcript=[FakeResponse(text=HOME_COM_MEUS_DOCUMENTOS), resp_pdf])
    info = menu_mod.abrir(client, "Meus documentos", saida=str(tmp_path), confirmar=False)
    assert info["tipo"] == "download"
    assert (tmp_path / info["nome"]).exists()


def test_abrir_mutante_com_confirmar_dispara_o_postback():
    resp_html = FakeResponse(
        text="<title>Chamado</title><p>ok</p>",
        headers={"content-type": "text/html"},
        url="https://x/chamado",
    )
    client = FakeClient(transcript=[FakeResponse(text=HOME_COM_MEUS_DOCUMENTOS), resp_html])
    info = menu_mod.abrir(client, "Abrir Chamado", confirmar=True)
    assert info["tipo"] == "html"


def test_abrir_wraps_postbackerror_as_menuerror():
    client = FakeClient(transcript=[FakeResponse(text=HOME_COM_MEUS_DOCUMENTOS)])
    with pytest.raises(menu_mod.MenuError):
        menu_mod.abrir(client, "Rótulo Inexistente", confirmar=False)


def test_abrir_follows_js_redirect_when_response_is_not_a_download(tmp_path):
    """Fase 5.1: antes desta mudança, `abrir` caía direto no `extract` (tipo
    "html") quando a resposta não era um arquivo — mesmo quando o corpo só
    apontava, via JS, pro arquivo real (o padrão que `documentos.baixar`/
    `estagios.baixar_guia` já seguiam)."""
    resp_redirect = FakeResponse(
        text='<script>window.open("https://x/final.pdf")</script>',
        headers={"content-type": "text/html"},
        url="https://x/intermediaria",
    )
    resp_pdf = FakeResponse(headers={"content-type": "application/pdf"}, content=b"%PDF-1.4")
    client = FakeClient(
        transcript=[FakeResponse(text=HOME_COM_MEUS_DOCUMENTOS), resp_redirect, resp_pdf],
    )
    info = menu_mod.abrir(client, "Meus documentos", saida=str(tmp_path), confirmar=False)
    assert info["tipo"] == "download"
    assert (tmp_path / info["nome"]).read_bytes() == b"%PDF-1.4"
