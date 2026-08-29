"""Inconsistências DELIBERADAS do contrato de exit code, preservadas de
propósito pela refatoração (ver Parte 2.5 do plano). NÃO "consertar" nenhuma
destas durante a migração — elas são dados congelados, não bugs a corrigir.
"""

import json

from nassaucli import ava as ava_mod
from nassaucli import ava_download
from nassaucli import disciplinas as disc_mod
from nassaucli import documentos as doc_mod
from nassaucli import menu as menu_mod
from nassaucli.infra.http.client import AuthExpiredError


def _error_json(msg):
    return json.dumps({"error": msg}, ensure_ascii=False, indent=2) + "\n"


def test_authexpired_is_3_in_ava_but_4_everywhere_else(run_cli, logged_in, monkeypatch):
    """FROZEN INCONSISTENCY. ava_cmds._run captura AuthExpiredError -> 3;
    portal_cmds/doc_cmds/menu_cmds/notas_cmds/raw_cmds -> 4."""
    monkeypatch.setattr(
        ava_mod.AVA, "progress", lambda self: (_ for _ in ()).throw(AuthExpiredError("expirou"))
    )
    r_ava = run_cli(["ava", "progresso"])
    assert r_ava.code == 3

    logged_in.raise_on_get(AuthExpiredError("expirou"))
    assert run_cli(["home"]).code == 4

    logged_in.raise_on_get(AuthExpiredError("expirou"))
    assert run_cli(["raw", "get", "/x"]).code == 4

    logged_in.raise_on_get(AuthExpiredError("expirou"))
    assert run_cli(["documentos", "listar"]).code == 4

    logged_in.raise_on_get(AuthExpiredError("expirou"))
    assert run_cli(["menu", "listar"]).code == 4

    logged_in.raise_on_get(AuthExpiredError("expirou"))
    assert run_cli(["notas"]).code == 4


def test_menuerror_is_4_in_listar_but_5_in_abrir(run_cli, logged_in, monkeypatch):
    """FROZEN INCONSISTENCY. MenuError -> 4 em cmd_listar, -> 5 em cmd_abrir."""
    monkeypatch.setattr(
        menu_mod, "itens", lambda portal: (_ for _ in ()).throw(menu_mod.MenuError("boom"))
    )
    r_listar = run_cli(["menu", "listar"])
    assert r_listar.code == 4
    assert r_listar.stdout == _error_json("boom")

    monkeypatch.setattr(
        menu_mod,
        "abrir",
        lambda portal, rotulo, **kw: (_ for _ in ()).throw(menu_mod.MenuError("boom")),
    )
    r_abrir = run_cli(["menu", "abrir", "X"])
    assert r_abrir.code == 5
    assert r_abrir.stdout == _error_json("boom")


def test_acao_nao_confirmada_is_2_and_beats_menuerror(run_cli, logged_in, monkeypatch):
    """AcaoNaoConfirmada é subclasse de MenuError mas é capturada primeiro -> 2."""
    monkeypatch.setattr(
        menu_mod,
        "abrir",
        lambda portal, rotulo, **kw: (_ for _ in ()).throw(
            menu_mod.AcaoNaoConfirmada("confirme com --confirmar")
        ),
    )
    r = run_cli(["menu", "abrir", "Abrir Chamado"])
    assert r.code == 2
    assert r.stdout == _error_json("confirme com --confirmar")


def test_documento_nao_encontrado_is_5_in_baixar_but_4_in_listar(run_cli, logged_in, monkeypatch):
    """DocumentoNaoEncontrado subclassa DocumentoError; cmd_listar só tem um
    `except DocumentoError` genérico -> 4 mesmo para a subclasse."""
    monkeypatch.setattr(
        doc_mod,
        "baixar",
        lambda portal, chave, saida: (_ for _ in ()).throw(
            doc_mod.DocumentoNaoEncontrado("não achei")
        ),
    )
    r_baixar = run_cli(["documentos", "baixar", "historico"])
    assert r_baixar.code == 5
    assert r_baixar.stdout == _error_json("não achei")

    monkeypatch.setattr(
        doc_mod,
        "listar",
        lambda portal: (_ for _ in ()).throw(doc_mod.DocumentoNaoEncontrado("não achei")),
    )
    r_listar = run_cli(["documentos", "listar"])
    assert r_listar.code == 4
    assert r_listar.stdout == _error_json("não achei")


def test_baixar_todas_disciplinas_returns_4_on_partial_failure(
    run_cli, logged_in, monkeypatch
):
    """`_baixar_todas` emite um payload de SUCESSO no stdout e ainda assim
    devolve o código 4 quando alguma disciplina falha isoladamente."""
    linha = {
        "nome": "Banco de Dados",
        "professor": "X",
        "data_inicio": "01/01/2026",
        "ctl": "ctl00",
        "widget_name": "wt1",
    }
    monkeypatch.setattr(disc_mod, "listar", lambda portal, **kw: [linha])
    monkeypatch.setattr(
        ava_mod.AVA,
        "trocar_disciplina",
        lambda self, nome, pausa=0: {
            "anterior": {},
            "atual": {"uuid": "u1", "name": nome},
            "http": None,
            "url_final": None,
            "navegou_para_ava": True,
        },
    )
    monkeypatch.setattr(
        ava_mod.AVA,
        "discipline",
        lambda self, light=False: {"uuid": "u1", "name": "Banco de Dados"},
    )
    monkeypatch.setattr(
        ava_download,
        "baixar_disciplina",
        lambda ava, disc, **kw: (_ for _ in ()).throw(RuntimeError("falhou")),
    )

    r = run_cli(["ava", "baixar", "--todas-disciplinas"])
    assert r.code == 4
    payload = json.loads(r.stdout)
    assert payload["falhas"] == 1
    assert payload["disciplinas"] == 1
    assert payload["resultado"][0]["status"] == "erro"
    assert "RuntimeError: falhou" in payload["resultado"][0]["erro"]
