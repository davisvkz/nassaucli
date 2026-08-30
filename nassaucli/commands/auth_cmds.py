"""Comandos de autenticação: login, whoami, logout, accounts."""

import enum
import sys
from typing import Optional

import typer

from nassaucli.cli import errors as policies
from nassaucli.cli.params import Account, Table
from nassaucli.cli.runtime import NassauCommand, policy
from nassaucli.constants import DEFAULT_HOST
from nassaucli.errors import CliError
from nassaucli.infra.cookies.browser import extract
from nassaucli.infra.http.client import AuthExpiredError
from nassaucli.infra.storage import session_store as session
from nassaucli.output import emit

# Endpoint autenticado usado para validar/estabelecer a sessão (dispara o SSO).
VALIDATE_PATH = "/IdPRouter/SelectCourse.aspx"


def _probe(cookies, container):
    """Constrói um Client, força o SSO e valida. Retorna (dict, client)."""
    client = container.build_client(cookies=cookies, host=DEFAULT_HOST)
    try:
        resp = client.get(VALIDATE_PATH)
        authenticated = "/IdP/Login.aspx" not in str(resp.url)
        status = resp.status_code
        final = str(resp.url)
    except AuthExpiredError:
        authenticated, status, final = False, None, None
    return (
        {"status": status, "final_url": final, "authenticated": authenticated},
        client,
    )


class Browser(str, enum.Enum):
    chromium = "chromium"
    chrome = "chrome"
    brave = "brave"
    edge = "edge"


def register(app: typer.Typer) -> None:
    @app.command("login", cls=NassauCommand, help="Importa a sessão logada do navegador.")
    @policy(policies.LOGIN)
    def login(
        ctx: typer.Context,
        browser: Browser = typer.Option(
            Browser.chromium, "--browser",
            help="Navegador de origem dos cookies (padrão: chromium).",
        ),
        cookie_header: Optional[str] = typer.Option(
            None, "--cookie-header",
            help="Alternativa: cole o header Cookie do DevTools ('-' lê do stdin; "
                 "'--cookie-header' sozinho também lê do stdin).",
        ),
        account_name: str = typer.Option(
            "default", "--account-name", help="Nome da conta a salvar (padrão: default).",
        ),
        account: Account = None,
        table: Table = False,
    ):
        if cookie_header is not None:
            raw = cookie_header
            if raw == "-":
                raw = sys.stdin.read()
            cookies = session.parse_cookie_header(raw)
            source = "cookie-header"
            if not cookies:
                raise CliError("Nenhum cookie válido no header fornecido.", 2)
        else:
            cookies = extract(browser=browser.value)
            source = f"browser:{browser.value}"

        probe, client = _probe(cookies, ctx.obj)

        if not probe["authenticated"]:
            raise CliError(
                "Os cookies foram lidos mas a sessão não pôde ser autenticada. "
                "Faça login em https://aluno.uninassau.edu.br/ no navegador e tente de novo.",
                2,
            )

        acc = account_name or "default"
        # Salva o jar já renovado pelo SSO (inclui a sessão da app), não só o extraído.
        session.save_session(acc, client.get_cookies(), meta={"source": source, "probe": probe})
        return {
            "ok": True,
            "account": acc,
            "cookies": len(client.get_cookies()),
            "source": source,
            "probe": probe,
        }

    @app.command("whoami", cls=NassauCommand, help="Mostra a sessão ativa e valida a autenticação.")
    @policy(policies.WHOAMI)
    def whoami(ctx: typer.Context, account: Account = None, table: Table = False):
        sess = session.load_session(account)
        if not sess or not sess.get("cookies"):
            raise CliError("Sem sessão ativa. Rode `nassau login`.", 3)

        probe, client = _probe(sess["cookies"], ctx.obj)

        if not probe["authenticated"]:
            raise CliError("Sessão expirada. Rode `nassau login` novamente.", 3)

        # Persiste o jar renovado.
        if sess.get("account") and sess["account"] != "env":
            session.update_cookies(sess["account"], client.get_cookies())

        return {
            "account": sess.get("account"),
            "saved_at": sess.get("saved_at"),
            "refreshed_at": sess.get("refreshed_at"),
            "cookies": len(sess.get("cookies", [])),
            "authenticated": True,
            "probe": probe,
        }

    @app.command("logout", cls=NassauCommand, help="Remove a sessão salva de uma conta.")
    def logout(ctx: typer.Context, account: Account = None, table: Table = False) -> int:
        acc = account or session.active_account()
        if not acc:
            raise CliError("Nenhuma conta para remover.", 1)
        ok = session.delete_session(acc)
        emit({"ok": ok, "account": acc}, table=table)
        return 0 if ok else 1

    accounts_app = typer.Typer(
        add_completion=False, pretty_exceptions_enable=False,
        invoke_without_command=True,
        help="Lista contas ou troca a ativa.",
    )
    app.add_typer(accounts_app, name="accounts")

    @accounts_app.callback(invoke_without_command=True)
    def accounts_default(ctx: typer.Context, account: Account = None, table: Table = False):
        # Réplica do truque `handler=None` do registry apagado: `nassau
        # accounts` sem subcomando se comporta como `accounts list` — mas
        # o callback de um Group não passa pelo NassauCommand.invoke, então
        # o mapeamento exceção/emit é feito à mão aqui mesmo — a mesma
        # ladder de `NassauCommand.invoke`, com GENERIC (sem regras de
        # domínio: `accounts` nunca teve `ErrorPolicy` própria).
        if ctx.invoked_subcommand is not None:
            return
        try:
            payload = session.list_accounts()
        except BrokenPipeError:
            raise typer.Exit(0) from None
        except KeyboardInterrupt:
            raise typer.Exit(130) from None
        except CliError as exc:
            from nassaucli.output import error
            raise typer.Exit(error(str(exc), exc.code)) from None
        except Exception as exc:  # catch-all genérico, igual ao de NassauCommand.invoke
            from nassaucli.output import error
            raise typer.Exit(error(f"{type(exc).__name__}: {exc}", 1)) from None
        emit(payload, table=table)
        raise typer.Exit(0)

    @accounts_app.command("list", cls=NassauCommand, help="Lista contas salvas.")
    def accounts_list(ctx: typer.Context, account: Account = None, table: Table = False):
        return session.list_accounts()

    @accounts_app.command("use", cls=NassauCommand, help="Define a conta ativa.")
    def accounts_use(
        ctx: typer.Context,
        name: str = typer.Argument(),
        account: Account = None,
        table: Table = False,
    ):
        try:
            session.set_active(name)
        except KeyError as exc:
            raise CliError(f"Conta não encontrada: {name}", 1) from exc
        return {"ok": True, "active": name}
