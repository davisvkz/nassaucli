"""Comandos de autenticação: login-cookie, whoami, logout, accounts."""

import sys

from nassaucli import session
from nassaucli.browser_cookies import CookieExtractionError, extract
from nassaucli.constants import DEFAULT_HOST
from nassaucli.output import emit, error
from nassaucli.transport import AuthExpiredError, Client, TransportError

# Endpoint autenticado usado para validar/estabelecer a sessão (dispara o SSO).
VALIDATE_PATH = "/IdPRouter/SelectCourse.aspx"


def _probe(cookies):
    """Constrói um Client, força o SSO e valida. Retorna (dict, client)."""
    client = Client(cookies=cookies, host=DEFAULT_HOST)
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


def cmd_login_cookie(args) -> int:
    if args.cookie_header is not None:
        raw = args.cookie_header
        if raw == "-":
            raw = sys.stdin.read()
        cookies = session.parse_cookie_header(raw)
        source = "cookie-header"
        if not cookies:
            return error("Nenhum cookie válido no header fornecido.", 2)
    else:
        try:
            cookies = extract(browser=args.browser)
        except CookieExtractionError as exc:
            return error(str(exc), 2)
        source = f"browser:{args.browser}"

    try:
        probe, client = _probe(cookies)
    except (TransportError,) as exc:
        return error(f"Falha ao validar a sessão: {exc}", 2)

    if not probe["authenticated"]:
        return error(
            "Os cookies foram lidos mas a sessão não pôde ser autenticada. "
            "Faça login em https://aluno.uninassau.edu.br/ no navegador e tente de novo.",
            2,
        )

    account = args.account_name or "default"
    # Salva o jar já renovado pelo SSO (inclui a sessão da app), não só o extraído.
    session.save_session(account, client.get_cookies(), meta={"source": source, "probe": probe})
    emit(
        {
            "ok": True,
            "account": account,
            "cookies": len(client.get_cookies()),
            "source": source,
            "probe": probe,
        },
        table=args.table,
    )
    return 0


def cmd_whoami(args) -> int:
    sess = session.load_session(args.account)
    if not sess or not sess.get("cookies"):
        return error("Sem sessão ativa. Rode `nassau login-cookie`.", 3)

    try:
        probe, client = _probe(sess["cookies"])
    except TransportError as exc:
        return error(f"Sessão inválida: {exc}", 3)

    if not probe["authenticated"]:
        return error("Sessão expirada. Rode `nassau login-cookie` novamente.", 3)

    # Persiste o jar renovado.
    if sess.get("account") and sess["account"] != "env":
        session.update_cookies(sess["account"], client.get_cookies())

    emit(
        {
            "account": sess.get("account"),
            "saved_at": sess.get("saved_at"),
            "refreshed_at": sess.get("refreshed_at"),
            "cookies": len(sess.get("cookies", [])),
            "authenticated": True,
            "probe": probe,
        },
        table=args.table,
    )
    return 0


def cmd_logout(args) -> int:
    account = args.account or session.active_account()
    if not account:
        return error("Nenhuma conta para remover.", 1)
    ok = session.delete_session(account)
    emit({"ok": ok, "account": account}, table=args.table)
    return 0 if ok else 1


def cmd_accounts(args) -> int:
    if args.accounts_action == "use":
        try:
            session.set_active(args.name)
        except KeyError:
            return error(f"Conta não encontrada: {args.name}", 1)
        emit({"ok": True, "active": args.name}, table=args.table)
        return 0
    emit(session.list_accounts(), table=args.table)
    return 0
