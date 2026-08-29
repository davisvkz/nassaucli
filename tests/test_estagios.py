"""`nassaucli.estagios`: leitura de /Estagios/ (processos e materiais de
apoio) + tentativa de download do guia.

Fixtures sintéticas: `estagios_vazio.html` (nenhum processo aberto — o caso
comum nesta conta ao vivo) e `estagios_com_processos.html` (2 processos
inventados, para testar a extração das colunas)."""

import os

import pytest

from nassaucli import estagios
from nassaucli import postback as postback_mod

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def _ler(nome):
    with open(os.path.join(FIXTURES, nome), encoding="utf-8") as fh:
        return fh.read()


@pytest.fixture
def vazio_html():
    return _ler("estagios_vazio.html")


@pytest.fixture
def com_processos_html():
    return _ler("estagios_com_processos.html")


class _FakePortal:
    pass


def test_processos_vazio_e_lista_vazia_nao_erro(vazio_html):
    assert estagios.processos(None, html=vazio_html) == []


def test_processos_com_dados_traz_as_colunas_certas(com_processos_html):
    linhas = estagios.processos(None, html=com_processos_html)
    assert len(linhas) == 2
    assert linhas[0]["Processo"] == "Estágio 2026.2"
    assert linhas[0]["Status"] == "Em andamento"
    assert linhas[0]["Local do Estágio"] == "Empresa Exemplo LTDA"
    assert linhas[0]["Tipo"] == "Obrigatório"
    assert linhas[0]["Data de abertura"] == "01/08/2026"
    assert linhas[1]["Processo"] == "Estágio 2026.1"


def test_materiais_marca_guia_disponivel_e_faq_indisponivel(vazio_html):
    itens = {i["slug"]: i for i in estagios.materiais(None, html=vazio_html)}
    assert itens["guia"]["disponivel"] is True
    assert itens["modelos-documentos"]["disponivel"] is True
    assert itens["faq"]["disponivel"] is False


def test_baixar_guia_levanta_erro_quando_postback_nao_navega(monkeypatch, vazio_html):
    """Achado ao vivo: o postback do guia é um __doPostBack de verdade, mas
    devolve a página idêntica (sem arquivo nem redirect) — `baixar_guia`
    precisa relatar isso como erro, não fingir sucesso."""

    def _fake_submit(portal, path, state, alvo, *, host=None, estado="completo",
                      event_argument=None, timeout=90):
        return _Resp(vazio_html)

    monkeypatch.setattr(postback_mod, "submit", _fake_submit)
    monkeypatch.setattr(estagios, "_html_atual", lambda portal: vazio_html)

    with pytest.raises(estagios.EstagioError):
        estagios.baixar_guia(_FakePortal(), "./saida")


class _Resp:
    def __init__(self, text):
        self.text = text
        self.status_code = 200
        self.headers = {"content-type": "text/html; charset=utf-8"}
        self.content = text.encode("utf-8")
        self.url = "https://aluno.uninassau.edu.br/Estagios/"
