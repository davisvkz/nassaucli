from nassaucli import notas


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


def test_coletar_no_fixture_real(meucursohome_html, monkeypatch):
    import nassaucli.disciplinas as disc_mod

    class _Resp:
        text = meucursohome_html
        url = "https://aluno.uninassau.edu.br/Aluno/MeuCursoHome.aspx"

    class _FakePortal:
        def get(self, path, host=None, timeout=45):
            return _Resp()

    monkeypatch.setattr(disc_mod, "_page_links", lambda html: [])
    monkeypatch.setattr(disc_mod, "_current_page", lambda html: 1)
    itens = notas.coletar(_FakePortal(), max_paginas=1)
    assert itens
    assert all("disciplina" in i and "avaliacoes" in i for i in itens)
