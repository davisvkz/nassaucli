"""Comportamento de `disciplinas.listar`/`selecionar` dirigido por HTML real
(a captura `meucursohome.html`, página 2 de 2) — nunca pelos privados
`_page_links`/`_current_page`. Ver test_notas.py para o cenário principal de
rebobinagem."""

import pytest

from nassaucli import disciplinas as disc_mod
from tests.conftest import FakeClient, FakeResponse

MEU_CURSO_URL = "https://aluno.uninassau.edu.br/Aluno/MeuCursoHome.aspx"


def test_listar_levanta_disciplinaerror_sem_marcador():
    client = FakeClient(transcript=[FakeResponse(text="<html>sem a lista</html>")])
    with pytest.raises(disc_mod.DisciplinaError):
        disc_mod.listar(client, pausa=0)


def test_listar_para_em_max_paginas_1_sem_rebobinar(meucursohome_html, como_pagina):
    """Com max_paginas=1 e a página já rebobinada para 1, nenhum POST de
    "próxima página" deve ocorrer (só o de rebobinagem, se necessário)."""
    pagina1_html = como_pagina(meucursohome_html, atual=1)
    client = FakeClient(transcript=[FakeResponse(text=pagina1_html, url=MEU_CURSO_URL)])

    itens = disc_mod.listar(client, max_paginas=1, pausa=0)

    assert len(itens) == 3
    assert [c[0] for c in client.calls] == ["GET"]  # já em página 1: zero POST


def test_selecionar_dispara_postback_da_disciplina_casada(meucursohome_html, como_pagina):
    pagina1_html = como_pagina(meucursohome_html, atual=1)
    resposta_final = FakeResponse(
        text="<html>ok</html>", url="https://serconnect.sereducacional.com/home"
    )
    client = FakeClient(
        transcript=[
            FakeResponse(text=meucursohome_html, url=MEU_CURSO_URL),
            FakeResponse(text=pagina1_html, url=MEU_CURSO_URL),
            resposta_final,
        ]
    )

    resultado = disc_mod.selecionar(client, "Sistemas Operacionais", pausa=0)

    assert resultado["linha"]["nome"] == "Sistemas Operacionais"
    assert resultado["navegou_para_ava"] is True
    assert [c[0] for c in client.calls] == ["GET", "POST", "POST"]


def test_selecionar_levanta_disciplinaerror_se_nao_encontrar(meucursohome_html, como_pagina):
    pagina1_html = como_pagina(meucursohome_html, atual=1)
    client = FakeClient(
        transcript=[
            FakeResponse(text=meucursohome_html, url=MEU_CURSO_URL),
            FakeResponse(text=pagina1_html, url=MEU_CURSO_URL),
        ]
    )
    with pytest.raises(disc_mod.DisciplinaError):
        disc_mod.selecionar(client, "Disciplina Que Não Existe", max_paginas=1, pausa=0)
