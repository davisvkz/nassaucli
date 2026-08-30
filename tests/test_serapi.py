"""`serapi.contadores` — raspagem do bloco `createCORSRequest` embutido em
MeuCursoHome.aspx e chamada ao host externo `serapi.azurewebsites.net` (ver
docstring de nassaucli/serapi.py, achado numa varredura de rede)."""

import os

import pytest
import tenacity

from nassaucli import serapi
from tests.conftest import FakeResponse

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def _read(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as fh:
        return fh.read()


COM_BLOCO = _read("meucurso_serapi.html")
SEM_BLOCO = "<html><body>nada aqui</body></html>"


class _FakePortal:
    """Só o suficiente de `Portal` para `contadores()`: `.get()`."""

    def __init__(self, htmls):
        self._htmls = list(htmls)
        self.gets = 0

    def get(self, path, host=None, timeout=45):
        self.gets += 1
        html = self._htmls.pop(0) if self._htmls else self._htmls[-1]
        return FakeResponse(text=html)


def test_raspar_bloco_extrai_url_token_e_body():
    dados = serapi._raspar_bloco(COM_BLOCO)
    assert dados["url"] == "https://serapi.azurewebsites.net/api/Turmas/QuantidadeMateriais"
    assert dados["token"] == "TOKEN-FAKE-DE-TESTE=="
    assert dados["body"] == '{"hash": "FAKEHASH123,FAKEHASH456"}'


def test_raspar_bloco_none_quando_ausente():
    assert serapi._raspar_bloco(SEM_BLOCO) is None


def test_contadores_renomeia_os_campos(monkeypatch):
    portal = _FakePortal([COM_BLOCO])

    class _FakeAnonSession:
        def post(self, url, headers=None, data=None, timeout=45):
            assert url == "https://serapi.azurewebsites.net/api/Turmas/QuantidadeMateriais"
            assert headers["X-BIGBRAIN"] == "TOKEN-FAKE-DE-TESTE=="
            return FakeResponse(
                text='[{"Identificador":"1.31.111","TotalRecado":1,"TotalMaterial":2,'
                     '"TotalSway":0,"TotalForms":3}]',
                headers={"content-type": "application/json"},
            )

    monkeypatch.setattr(serapi.curl_session, "create", lambda: _FakeAnonSession())
    itens = serapi.contadores(portal)
    assert itens == [{"turma": "1.31.111", "recados": 1, "materiais": 2, "sway": 0, "forms": 3}]


def test_contadores_tenta_de_novo_quando_bloco_some_do_primeiro_render(monkeypatch):
    """Confirmado ao vivo: o bloco some de alguns renders — `contadores()`
    tem que insistir antes de desistir (ver docstring do módulo)."""
    portal = _FakePortal([SEM_BLOCO, COM_BLOCO])

    class _FakeAnonSession:
        def post(self, url, headers=None, data=None, timeout=45):
            return FakeResponse(text="[]", headers={"content-type": "application/json"})

    monkeypatch.setattr(serapi.curl_session, "create", lambda: _FakeAnonSession())
    assert serapi.contadores(portal, tentativas=3, wait=tenacity.wait_none()) == []
    assert portal.gets == 2


def test_contadores_raises_when_block_never_appears(monkeypatch):
    portal = _FakePortal([SEM_BLOCO, SEM_BLOCO])
    with pytest.raises(serapi.SerapiError):
        serapi.contadores(portal, tentativas=2, wait=tenacity.wait_none())
