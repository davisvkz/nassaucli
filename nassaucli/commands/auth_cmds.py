"""Comandos de autenticação: login-cookie, whoami, logout, accounts."""

import sys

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


def cmd_login_cookie(ctx):
    args = ctx.args
    if args.cookie_header is not None:
        raw = args.cookie_header
        if raw == "-":
            raw = sys.stdin.read()
        cookies = session.parse_cookie_header(raw)
        source = "cookie-header"
        if not cookies:
            raise CliError("Nenhum cookie válido no header fornecido.", 2)
    else:
        cookies = extract(browser=args.browser)
        source = f"browser:{args.browser}"

    probe, client = _probe(cookies, ctx.c)

    if not probe["authenticated"]:
        raise CliError(
            "Os cookies foram lidos mas a sessão não pôde ser autenticada. "
            "Faça login em https://aluno.uninassau.edu.br/ no navegador e tente de novo.",
            2,
        )

    account = args.account_name or "default"
    # Salva o jar já renovado pelo SSO (inclui a sessão da app), não só o extraído.
    session.save_session(account, client.get_cookies(), meta={"source": source, "probe": probe})
    return {
        "ok": True,
        "account": account,
        "cookies": len(client.get_cookies()),
        "source": source,
        "probe": probe,
    }


def cmd_whoami(ctx):
    args = ctx.args
    sess = session.load_session(args.account)
    if not sess or not sess.get("cookies"):
        raise CliError("Sem sessão ativa. Rode `nassau login-cookie`.", 3)

    probe, client = _probe(sess["cookies"], ctx.c)

    if not probe["authenticated"]:
        raise CliError("Sessão expirada. Rode `nassau login-cookie` novamente.", 3)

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


def cmd_logout(ctx) -> int:
    args = ctx.args
    account = args.account or session.active_account()
    if not account:
        raise CliError("Nenhuma conta para remover.", 1)
    ok = session.delete_session(account)
    emit({"ok": ok, "account": account}, table=args.table)
    return 0 if ok else 1


def cmd_accounts(ctx):
    args = ctx.args
    if args.accounts_action == "use":
        try:
            session.set_active(args.name)
        except KeyError as exc:
            raise CliError(f"Conta não encontrada: {args.name}", 1) from exc
        return {"ok": True, "active": args.name}
    return session.list_accounts()
