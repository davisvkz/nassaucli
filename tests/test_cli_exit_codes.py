"""Matriz de códigos de saída da CLI: cada teste afirma o inteiro E o stdout
exato. Isto é o contrato congelado — nenhum destes valores pode mudar
durante a refatoração."""

import json

from nassaucli import __version__
from nassaucli.infra.http.client import AuthExpiredError

NO_SESSION_MSG = (
    "Nenhuma sessão ativa. Rode `nassau login` "
    "(faça login em https://aluno.uninassau.edu.br/ no navegador antes)."
)


def _error_json(msg):
    return json.dumps({"error": msg}, ensure_ascii=False, indent=2) + "\n"


# --- NoSessionError -> 3, sem qualquer sessão configurada ---


def test_no_session_notas(run_cli):
    r = run_cli(["notas"])
    assert r.code == 3
    assert r.stdout == _error_json(NO_SESSION_MSG)
    assert r.stderr == ""


def test_no_session_portal_screen(run_cli):
    r = run_cli(["home"])
    assert r.code == 3
    assert r.stdout == _error_json(NO_SESSION_MSG)


def test_no_session_documentos_listar(run_cli):
    r = run_cli(["documentos", "listar"])
    assert r.code == 3
    assert r.stdout == _error_json(NO_SESSION_MSG)


def test_no_session_menu_abrir(run_cli):
    r = run_cli(["menu", "abrir", "X"])
    assert r.code == 3
    assert r.stdout == _error_json(NO_SESSION_MSG)


def test_no_session_ava_login(run_cli):
    r = run_cli(["ava", "login"])
    assert r.code == 3
    assert r.stdout == _error_json(NO_SESSION_MSG)


def test_no_session_raw_get(run_cli):
    r = run_cli(["raw", "get", "/x"])
    assert r.code == 3
    assert r.stdout == _error_json(NO_SESSION_MSG)


# --- whoami: mesma família (3), mensagem DIFERENTE ---


def test_whoami_sem_sessao(run_cli):
    r = run_cli(["whoami"])
    assert r.code == 3
    assert r.stdout == _error_json("Sem sessão ativa. Rode `nassau login`.")


# --- as exceções fora da família "sem sessão" ---


def test_logout_sem_conta_e_1_nao_3(run_cli):
    r = run_cli(["logout"])
    assert r.code == 1
    assert r.stdout == _error_json("Nenhuma conta para remover.")


def test_accounts_use_desconhecida_e_1(run_cli):
    r = run_cli(["accounts", "use", "zz"])
    assert r.code == 1
    assert r.stdout == _error_json("Conta não encontrada: zz")


def test_accounts_bare_lista(run_cli):
    r = run_cli(["accounts"])
    assert r.code == 0
    esperado = json.dumps({"active": None, "accounts": []}, ensure_ascii=False, indent=2)
    assert r.stdout == esperado + "\n"


# --- erros de uso (2), antes de qualquer sessão ---


def test_raw_post_data_invalido(run_cli):
    r = run_cli(["raw", "post", "/x", "--data", "{bad"])
    assert r.code == 2
    payload = json.loads(r.stdout)
    assert payload["error"].startswith("--data inválido: ")


def test_raw_screenservice_ref_curto(run_cli):
    r = run_cli(["raw", "screenservice", "A/B"])
    assert r.code == 2
    assert r.stdout == _error_json("Ref deve ser <Module>/<Block>/<Action>")


def test_ava_baixar_unidade_com_todas_e_2_sem_qualquer_sessao(run_cli):
    r = run_cli(["ava", "baixar", "--todas-disciplinas", "--unidade", "u"])
    assert r.code == 2
    assert r.stdout == _error_json("--unidade não faz sentido com --todas-disciplinas.")


def test_ava_baixar_sem_alvo(run_cli, logged_in):
    r = run_cli(["ava", "baixar"])
    assert r.code == 2
    assert r.stdout == _error_json("Informe --unidade <uuid>, --tudo ou --todas-disciplinas.")


def test_documentos_baixar_sem_chave(run_cli, logged_in):
    r = run_cli(["documentos", "baixar"])
    assert r.code == 2
    assert r.stdout == _error_json('Informe <slug|"texto do link"> ou --tudo.')


# --- erros de uso do argparse: SystemExit(2), stderr, stdout vazio ---


def test_usage_error_bogus_command(run_cli):
    r = run_cli(["bogus"], expect_systemexit=True)
    assert r.sysexit == 2
    assert r.stdout == ""
    # "Usage:" (maiúsculo) é o click/typer por baixo desde a migração pra
    # typer; era "usage:" (minúsculo) no argparse — só a formatação mudou.
    assert "usage: nassau" in r.stderr.lower()


def test_usage_error_ava_sem_subcomando(run_cli):
    r = run_cli(["ava"], expect_systemexit=True)
    assert r.sysexit == 2
    assert r.stdout == ""


def test_usage_error_documentos_sem_subcomando(run_cli):
    r = run_cli(["documentos"], expect_systemexit=True)
    assert r.sysexit == 2
    assert r.stdout == ""


def test_usage_error_menu_sem_subcomando(run_cli):
    r = run_cli(["menu"], expect_systemexit=True)
    assert r.sysexit == 2
    assert r.stdout == ""


def test_usage_error_raw_sem_subcomando(run_cli):
    r = run_cli(["raw"], expect_systemexit=True)
    assert r.sysexit == 2
    assert r.stdout == ""


def test_usage_error_legado_sem_subcomando(run_cli):
    r = run_cli(["legado"], expect_systemexit=True)
    assert r.sysexit == 2
    assert r.stdout == ""


def test_usage_error_raw_get_sem_path(run_cli):
    r = run_cli(["raw", "get"], expect_systemexit=True)
    assert r.sysexit == 2
    assert r.stdout == ""


def test_version_exits_0_on_stdout(run_cli):
    r = run_cli(["--version"], expect_systemexit=True)
    assert r.sysexit == 0
    assert r.stdout == f"nassau {__version__}\n"
    assert r.stderr == ""


# --- os três catch-alls de main() ---


def test_broken_pipe_returns_0(run_cli, exploding_handler):
    exploding_handler(BrokenPipeError())
    r = run_cli(["accounts"])
    assert r.code == 0
    assert r.stdout == ""


def test_keyboard_interrupt_returns_130(run_cli, exploding_handler):
    exploding_handler(KeyboardInterrupt())
    r = run_cli(["accounts"])
    assert r.code == 130
    assert r.stdout == ""


def test_catchall_returns_1_with_typed_message(run_cli, exploding_handler):
    exploding_handler(ValueError("boom"))
    r = run_cli(["accounts"])
    assert r.code == 1
    assert r.stdout == _error_json("ValueError: boom")


# --- contrato de stream: erros SEMPRE em stdout, nunca stderr ---


def test_errors_go_to_stdout_not_stderr(run_cli):
    for argv in (["notas"], ["logout"], ["raw", "screenservice", "A/B"]):
        r = run_cli(argv)
        assert r.stderr == "", argv
        assert r.stdout != "", argv


# --- AuthExpiredError -> 4 fora do grupo ava (ver test_cli_exit_codes_inconsistencies) ---


def test_authexpired_is_4_for_portal_screen(run_cli, logged_in):
    logged_in.raise_on_get(AuthExpiredError("expirou"))
    r = run_cli(["home"])
    assert r.code == 4
    assert r.stdout == _error_json("expirou")
