"""`documentos.baixar`/`baixar_tudo`: resolve o slug/rótulo, dispara o
postback e salva o PDF sob um nome ESTÁVEL (por slug, não pelo nome que o
servidor sugere a cada geração)."""

import pytest

from nassaucli import documentos as doc_mod
from tests.conftest import FakeClient, FakeResponse

HOME_RELATORIOS = """
<html><body>
<form>
<input type="hidden" name="__OSVSTATE" value="s1">
<a onclick="__doPostBack('wt1','')">Histórico Acadêmico</a>
</form>
</body></html>
"""


def test_baixar_by_slug_saves_as_stable_pdf_name(tmp_path):
    pdf_resp = FakeResponse(
        headers={"content-type": "application/pdf"}, content=b"%PDF-1.4 conteudo"
    )
    client = FakeClient(transcript=[FakeResponse(text=HOME_RELATORIOS), pdf_resp])
    info = doc_mod.baixar(client, "historico", str(tmp_path))
    assert info["nome"] == "historico.pdf"
    assert info["slug"] == "historico"
    assert info["rotulo"] == "Histórico Acadêmico"
    assert (tmp_path / "historico.pdf").read_bytes() == b"%PDF-1.4 conteudo"


def test_baixar_by_free_text_label_has_no_slug(tmp_path):
    pdf_resp = FakeResponse(
        headers={"content-type": "application/pdf"}, content=b"%PDF-1.4"
    )
    client = FakeClient(transcript=[FakeResponse(text=HOME_RELATORIOS), pdf_resp])
    info = doc_mod.baixar(client, "Histórico Acadêmico", str(tmp_path))
    assert info["slug"] is None
    assert info["rotulo"] == "Histórico Acadêmico"


def test_baixar_raises_documento_nao_encontrado_when_no_link():
    client = FakeClient(transcript=[FakeResponse(text=HOME_RELATORIOS)])
    with pytest.raises(doc_mod.DocumentoNaoEncontrado):
        doc_mod.baixar(client, "vinculo", "/tmp")


def test_baixar_follows_js_redirect_when_response_is_not_a_download(tmp_path, logged_in):
    """`baixar` cai para `media.download(..., client=portal.client)` quando o
    postback devolve um redirect client-side em vez do arquivo — por isso
    precisa de um `auth.Portal` de verdade (com `.client`), não só o
    `transport.Client` cru."""
    html_redirect = FakeResponse(
        text='<script>window.open("https://x/final.pdf")</script>',
        headers={"content-type": "text/html"},
        url="https://x/outra",
    )
    pdf_final = FakeResponse(headers={"content-type": "application/pdf"}, content=b"%PDF-1.4")
    logged_in.kwargs["transcript"] = [
        FakeResponse(text=HOME_RELATORIOS),
        html_redirect,
        pdf_final,
    ]
    from nassaucli.infra.http.portal import Portal

    portal = Portal()
    info = doc_mod.baixar(portal, "historico", str(tmp_path))
    assert info["nome"] == "historico.pdf"


def test_baixar_raises_documentoerror_when_no_redirect_and_not_a_download():
    sem_link = FakeResponse(
        text="<html>não gerou nada</html>",
        headers={"content-type": "text/html"},
        url="https://x/mesma",
    )
    client = FakeClient(transcript=[FakeResponse(text=HOME_RELATORIOS), sem_link])
    with pytest.raises(doc_mod.DocumentoError):
        doc_mod.baixar(client, "historico", "/tmp")


def test_baixar_tudo_mixes_ok_and_erro_statuses(tmp_path, monkeypatch):
    slugs = list(doc_mod.CATALOGO)

    def _fake_baixar(portal, chave, saida):
        if chave == slugs[0]:
            return {"skipped": False, "path": str(tmp_path / "x.pdf"), "size": 1,
                     "nome": "x.pdf", "slug": chave, "rotulo": doc_mod.CATALOGO[chave]}
        raise doc_mod.DocumentoNaoEncontrado(f"sem link para {chave}")

    monkeypatch.setattr(doc_mod, "baixar", _fake_baixar)
    out = doc_mod.baixar_tudo(FakeClient(), str(tmp_path), pausa=0)

    assert len(out) == len(slugs)
    ok = [o for o in out if o["status"] == "ok"]
    erro = [o for o in out if o["status"] == "erro"]
    assert len(ok) == 1
    assert len(erro) == len(slugs) - 1
    assert erro[0]["slug"] == slugs[1]
    assert "erro" in erro[0]
