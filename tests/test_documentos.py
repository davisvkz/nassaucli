import os

import pytest

from nassaucli import documentos
from nassaucli import postback as postback_mod
from nassaucli.media import files as media_files

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


class _Resp:
    def __init__(self, text):
        self.text = text
        self.status_code = 200
        self.headers = {"content-type": "text/html; charset=utf-8"}
        self.content = text.encode("utf-8")
        self.url = "https://aluno.uninassau.edu.br/Aluno/ComprovanteRenovacao.aspx"


class _FakePortal:
    """Só o suficiente para `documentos.listar` (chama portal.get)."""

    def __init__(self, html):
        self._html = html

    def get(self, path, host=None, params=None, timeout=45):
        return _Resp(self._html)


def test_listar_cobre_todo_o_catalogo(relatorios_html):
    portal = _FakePortal(relatorios_html)
    itens = documentos.listar(portal)
    slugs = {i["slug"] for i in itens}
    assert slugs == set(documentos.CATALOGO)
    assert all(i["disponivel"] for i in itens)


def test_listar_reporta_drift_quando_rotulo_some():
    html_sem_historico = "<html><body>nada aqui</body></html>"
    portal = _FakePortal(html_sem_historico)
    itens = documentos.listar(portal)
    hist = next(i for i in itens if i["slug"] == "historico")
    assert hist["disponivel"] is False


# --- comprovante de renovação por período (fixtura sintética) ---

@pytest.fixture
def comprovante_html():
    with open(os.path.join(FIXTURES, "comprovante_renovacao.html"), encoding="utf-8") as fh:
        return fh.read()


def test_periodos_comprovante_descarta_o_placeholder_selecione(comprovante_html):
    portal = _FakePortal(comprovante_html)
    assert documentos.periodos_comprovante(portal) == ["20261", "20262"]


def test_baixar_comprovante_sem_periodo_usa_o_mais_recente(monkeypatch, comprovante_html):
    capturado = {}

    def _fake_submit(portal, path, state, alvo, *, host=None, estado="completo",
                      event_argument=None, timeout=90):
        capturado["state"] = state
        return _Resp('<a href="javascript:__osredirect(\'https://x/comprovante.pdf\')">x</a>')

    monkeypatch.setattr(postback_mod, "submit", _fake_submit)
    # `salvar_ou_seguir_redirect` (media/files.py) fecha sobre estes nomes no
    # próprio módulo — patchear `documentos.media.X` não alcançaria a lógica,
    # que agora mora dentro de `media.files`, não em `documentos.py`.
    monkeypatch.setattr(media_files, "is_download", lambda resp: False)
    monkeypatch.setattr(
        media_files, "url_de_redirect_js", lambda html: "https://x/comprovante.pdf"
    )
    monkeypatch.setattr(
        media_files, "download",
        lambda url, dest, client=None: {"skipped": False, "path": dest, "size": 1},
    )

    portal = _FakePortal(comprovante_html)
    portal.client = None
    info = documentos.baixar_comprovante(portal, None, "./documentos")
    assert info["periodo"] == "20262"
    assert capturado["state"]["wt6_block_wtPeriodoLetivoSelect"] == "20262"


def test_baixar_comprovante_periodo_inexistente_levanta_documentonaoencontrado(comprovante_html):
    portal = _FakePortal(comprovante_html)
    with pytest.raises(documentos.DocumentoNaoEncontrado):
        documentos.baixar_comprovante(portal, "20259", "./documentos")
