"""`nassaucli.pagamentos`: leitura das cobranças "A pagar" e resolução (só
sob confirmação) do PIX copia-e-cola de uma delas.

`fin.html` é sintético (`tests/fixtures/pagamentos_apagar.html`), mas
estruturalmente igual ao que `nassau financeiro --html` trouxe ao vivo:
2 cobranças, cada uma com um botão "PIX" resolvível por postback (OsAjax).
"""

import os

import pytest

from nassaucli import pagamentos
from nassaucli import postback as postback_mod

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


@pytest.fixture
def apagar_html():
    with open(os.path.join(FIXTURES, "pagamentos_apagar.html"), encoding="utf-8") as fh:
        return fh.read()


def test_linhas_apagar_conta_as_duas_cobrancas(apagar_html):
    assert len(pagamentos._linhas_apagar(apagar_html)) == 2


def test_cobrancas_traz_indice_1_based_e_campos_da_tabela(apagar_html):
    itens = pagamentos.cobrancas(apagar_html)
    assert [i["indice"] for i in itens] == [1, 2]
    assert itens[0]["Cobrança"] == "Mensalidade EAD SET/2026"
    assert itens[1]["Cobrança"] == "Mensalidade EAD OUT/2026"


def test_pix_sem_confirmar_levanta_acao_nao_confirmada(apagar_html):
    with pytest.raises(pagamentos.AcaoNaoConfirmada):
        pagamentos.pix(portal=None, html=apagar_html, indice=1)


def test_pix_indice_fora_do_intervalo(apagar_html):
    with pytest.raises(pagamentos.PagamentosError):
        pagamentos.pix(portal=None, html=apagar_html, indice=3, confirmar=True)
    with pytest.raises(pagamentos.PagamentosError):
        pagamentos.pix(portal=None, html=apagar_html, indice=0, confirmar=True)


class _FakePortal:
    pass


def test_pix_resolve_o_alvo_da_linha_certa_e_devolve_o_codigo(monkeypatch, apagar_html):
    """A cobrança 2 só tem um botão (PIX); a 1 tem PIX + Crédito — garante
    que o alvo resolvido é sempre o da LINHA pedida, não o primeiro PIX da
    página inteira."""
    capturados = []

    def _fake_submit(portal, path, state, alvo, *, host=None, estado="completo",
                      event_argument=None, timeout=90):
        capturados.append(alvo)
        return _Resp(
            '<span id="x_wtCopiaCodPIX">00020126580014BR.GOV.BCB.PIX-FAKE</span>'
        )

    monkeypatch.setattr(postback_mod, "submit", _fake_submit)

    r = pagamentos.pix(_FakePortal(), apagar_html, 2, confirmar=True)
    assert r == {"indice": 2, "codigo_pix": "00020126580014BR.GOV.BCB.PIX-FAKE"}
    assert len(capturados) == 1
    assert "ctl04" in capturados[0]["target"]  # linha 2, não a linha 1 (ctl03)


def test_pix_sem_codigo_na_resposta_levanta_erro(monkeypatch, apagar_html):
    monkeypatch.setattr(
        postback_mod, "submit",
        lambda *a, **kw: _Resp("<html>sem o campo esperado</html>"),
    )
    with pytest.raises(pagamentos.PagamentosError):
        pagamentos.pix(_FakePortal(), apagar_html, 1, confirmar=True)


class _Resp:
    def __init__(self, text):
        self.text = text
