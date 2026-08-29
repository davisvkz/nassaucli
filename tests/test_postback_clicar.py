"""`postback.clicar`/`resolveu`: a máquina de tentativa-por-candidato para
ações de leitura vs. a exigência de candidato único para ações mutantes."""

import pytest

from nassaucli import postback
from tests.conftest import FakeClient, FakeResponse

HTML_DOIS_CANDIDATOS = """
<html><body>
<form>
<input type="hidden" name="__OSVSTATE" value="s1">
<input type="hidden" name="__VIEWSTATE" value="v1">
<input type="hidden" name="__VIEWSTATEGENERATOR" value="g1">
<a onclick="__doPostBack('wt1','')">Baixar Relatório</a>
<a onclick="__doPostBack('wt2','')">Baixar Relatório</a>
</form>
</body></html>
"""

HTML_UM_CANDIDATO = """
<html><body>
<form>
<input type="hidden" name="__OSVSTATE" value="s1">
<a onclick="__doPostBack('wt1','')">Abrir Chamado</a>
</form>
</body></html>
"""


PATH = "/portalaluno/Relatorios.aspx"


def test_clicar_raises_when_no_candidate_matches():
    client = FakeClient()
    with pytest.raises(postback.PostbackError):
        postback.clicar(client, PATH, HTML_UM_CANDIDATO, "Rótulo Que Não Existe")


def test_clicar_mutante_raises_on_ambiguous_candidates():
    client = FakeClient()
    with pytest.raises(postback.PostbackError):
        postback.clicar(client, PATH, HTML_DOIS_CANDIDATOS, "Baixar Relatório", mutante=True)


def test_clicar_mutante_submits_the_single_candidate():
    resp = FakeResponse(text="<html>ok</html>", url="https://x/destino.pdf")
    client = FakeClient(transcript=[resp])
    resultado = postback.clicar(client, PATH, HTML_UM_CANDIDATO, "Abrir Chamado", mutante=True)
    assert resultado["tentativas"] == 1
    assert client.calls[0][0] == "POST"
    assert client.calls[0][2]["data"]["__EVENTTARGET"] == "wt1"


def test_clicar_leitura_tries_candidates_in_order_until_one_resolves():
    """1ª tentativa "não resolve" (volta pra mesma página); 2ª resolve."""
    nao_resolveu = FakeResponse(
        text=HTML_DOIS_CANDIDATOS,
        url=f"https://x{PATH}",  # mesmo path -> resolveu() == False
        headers={"content-type": "text/html"},
    )
    resolveu = FakeResponse(
        text="ok",
        url="https://x/sucesso.pdf",
        headers={"content-type": "text/html"},
    )
    client = FakeClient(transcript=[nao_resolveu, resolveu])
    resultado = postback.clicar(client, PATH, HTML_DOIS_CANDIDATOS, "Baixar Relatório")
    assert resultado["tentativas"] == 2


def test_clicar_leitura_raises_when_no_candidate_resolves():
    nao_resolveu = FakeResponse(
        text=HTML_DOIS_CANDIDATOS, url=f"https://x{PATH}", headers={"content-type": "text/html"}
    )
    client = FakeClient(transcript=[nao_resolveu, nao_resolveu])
    with pytest.raises(postback.PostbackError):
        postback.clicar(client, PATH, HTML_DOIS_CANDIDATOS, "Baixar Relatório")


def test_resolveu_true_for_non_html_content_type():
    resp = FakeResponse(headers={"content-type": "application/pdf"})
    assert postback.resolveu(resp, "/x") is True


def test_resolveu_true_for_attachment_disposition():
    resp = FakeResponse(
        headers={"content-type": "text/html", "content-disposition": "attachment; filename=x"}
    )
    assert postback.resolveu(resp, "/x") is True


def test_resolveu_true_for_pdf_magic_bytes():
    resp = FakeResponse(
        headers={"content-type": "text/html"}, content=b"%PDF-1.4 resto"
    )
    assert postback.resolveu(resp, "/x") is True


def test_resolveu_true_when_final_url_left_the_page():
    resp = FakeResponse(
        headers={"content-type": "text/html"},
        url="https://aluno.uninassau.edu.br/outra-pagina",
        content=b"",
    )
    assert postback.resolveu(resp, "/portalaluno/Relatorios.aspx") is True


def test_resolveu_false_when_it_bounces_back_to_the_same_page():
    path = "/portalaluno/Relatorios.aspx"
    resp = FakeResponse(
        headers={"content-type": "text/html"},
        url=f"https://aluno.uninassau.edu.br{path}",
        content=b"",
    )
    assert postback.resolveu(resp, path) is False


def test_submit_minimo_sends_only_5_fields():
    client = FakeClient(transcript=[FakeResponse()])
    state = {"__OSVSTATE": "s", "__VIEWSTATE": "v", "__VIEWSTATEGENERATOR": "g", "extra": "x"}
    postback.submit(client, "/x", state, {"target": "wt1", "arg": ""}, estado="minimo")
    data = client.calls[0][2]["data"]
    assert set(data) == {"__EVENTTARGET", "__EVENTARGUMENT", "__OSVSTATE", "__VIEWSTATE",
                          "__VIEWSTATEGENERATOR"}


def test_submit_completo_reenvia_todos_os_campos():
    client = FakeClient(transcript=[FakeResponse()])
    state = {"__OSVSTATE": "s", "extra": "x"}
    postback.submit(client, "/x", state, {"target": "wt1", "arg": ""})
    data = client.calls[0][2]["data"]
    assert data["extra"] == "x"


def test_form_state_raises_without_osvstate():
    with pytest.raises(postback.PostbackError):
        postback.form_state("<html>sem hidden fields</html>")
