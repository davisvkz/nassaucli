import pytest

from nassaucli import disciplinas as disc_mod
from nassaucli import notas
from tests.conftest import FakeClient, FakeResponse

MEU_CURSO_URL = "https://aluno.uninassau.edu.br/Aluno/MeuCursoHome.aspx"


def test_nota_ausente_vira_none():
    bruto = "- - 1ª AVALIAÇÃO DATA DE INÍCIO 20/07/2026 Nota média da turma 0.00"
    info = notas.parse_linha(bruto)
    assert info["avaliacoes"] == [{"nome": "1ª AVALIAÇÃO", "nota": None}]
    assert info["media_turma"] == 0.0


def test_nota_numerica_com_virgula():
    bruto = ("8,50 1ª AVALIAÇÃO DATA DE INÍCIO 20/07/2026 "
             "Nota média da turma 7,20 9,00 2ª AVALIAÇÃO")
    info = notas.parse_linha(bruto)
    assert info["avaliacoes"] == [
        {"nome": "1ª AVALIAÇÃO", "nota": 8.5},
        {"nome": "2ª AVALIAÇÃO", "nota": 9.0},
    ]
    assert info["media_turma"] == 7.2


def test_sem_media_turma_vira_none():
    info = notas.parse_linha("- - 1ª AVALIAÇÃO DATA DE INÍCIO 01/10/2026")
    assert info["media_turma"] is None


def test_coletar_rebobina_para_pagina_1_e_coleta(meucursohome_html, como_pagina):
    """A captura real de `meucursohome.html` é a PÁGINA 2 de 2 (confirmado:
    `_current_page` == 2, um único link `ListNavigation_PageNumber` -> página
    1). `disciplinas.listar` precisa rebobinar via postback antes de coletar.

    Isto substitui o teste antigo que monkeypatchava os privados
    `disc_mod._page_links`/`_current_page` — aqui afirmamos a CONSEQUÊNCIA
    OBSERVÁVEL (um GET seguido de um POST mirando o widget da página 1),
    sem acoplar o teste à implementação do loop de paginação."""
    pagina1_html = como_pagina(meucursohome_html, atual=1)
    client = FakeClient(
        transcript=[
            FakeResponse(text=meucursohome_html, url=MEU_CURSO_URL),
            FakeResponse(text=pagina1_html, url=MEU_CURSO_URL),
        ]
    )

    itens = notas.coletar(client, max_paginas=2, pausa=0)

    assert itens
    assert all("disciplina" in i and "avaliacoes" in i for i in itens)
    assert [nomes["disciplina"] for nomes in itens] == [
        "Inteligência Artificial Aplicada (Tecnologias)",
        "Programação Orientada a Objetos",
        "Sistemas Operacionais",
    ]

    assert [c[0] for c in client.calls] == ["GET", "POST"]
    assert client.calls[1][2]["data"]["__EVENTTARGET"].endswith("wtLink8")


def test_coletar_com_periodo_troca_a_timeline_antes_de_listar(meucursohome_html, como_pagina):
    """`periodo="2026.2"` dispara PRIMEIRO o postback de `trocar_periodo`
    (GET + POST) e só então segue o fluxo normal de `listar` (que aqui ainda
    rebobina, pois o HTML devolvido pelo postback de período é a mesma
    captura de página 2) — GET, POST (troca de período), POST (rebobinagem)."""
    pagina1_html = como_pagina(meucursohome_html, atual=1)
    client = FakeClient(
        transcript=[
            FakeResponse(text=meucursohome_html, url=MEU_CURSO_URL),  # trocar_periodo: GET
            FakeResponse(text=meucursohome_html, url=MEU_CURSO_URL),  # trocar_periodo: POST
            FakeResponse(text=pagina1_html, url=MEU_CURSO_URL),       # listar: rebobinagem
        ]
    )

    itens = notas.coletar(client, max_paginas=2, pausa=0, periodo="2026.2")

    assert itens
    assert [c[0] for c in client.calls] == ["GET", "POST", "POST"]
    # o alvo do 2º call (troca de período) é o widget do BoxPeriodo "2026.2"
    assert "wtDivTimeLine" in client.calls[1][2]["data"]["__EVENTTARGET"]


def test_coletar_com_periodo_inexistente_levanta_disciplinaerror(meucursohome_html):
    client = FakeClient(transcript=[FakeResponse(text=meucursohome_html, url=MEU_CURSO_URL)])
    with pytest.raises(disc_mod.DisciplinaError, match="2099.1"):
        notas.coletar(client, pausa=0, periodo="2099.1")


def test_periodos_lista_os_rotulos_da_timeline(meucursohome_html):
    client = FakeClient(transcript=[FakeResponse(text=meucursohome_html, url=MEU_CURSO_URL)])
    assert disc_mod.periodos(client) == ["2026.2", "2027.1", "2027.2", "2028.1", "2028.2"]
