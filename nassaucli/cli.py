"""nassau — CLI do Portal do Aluno UNINASSAU.

Saída JSON por padrão (pipeável a `jq`); use --table para leitura humana.
Autenticação por reuso dos cookies do navegador (`login-cookie`).
"""

import argparse
import sys

from nassaucli import __version__, endpoints
from nassaucli.commands import auth_cmds, portal_cmds, raw_cmds
from nassaucli.constants import DEFAULT_HOST, HOST_SEREDUC
from nassaucli.output import error


def _add_common(p):
    p.add_argument("--account", help="Conta a usar (padrão: ativa).")
    p.add_argument("--table", action="store_true", help="Saída em tabela em vez de JSON.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nassau",
        description="CLI do Portal do Aluno UNINASSAU (reusa cookies do navegador).",
    )
    parser.add_argument("--version", action="version", version=f"nassau {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    # --- auth ---
    p = sub.add_parser("login-cookie", help="Importa a sessão logada do navegador.")
    p.add_argument("--browser", default="chromium",
                   choices=["chromium", "chrome", "brave", "edge"],
                   help="Navegador de origem dos cookies (padrão: chromium).")
    p.add_argument("--cookie-header", nargs="?", const="-", default=None,
                   help="Alternativa: cole o header Cookie do DevTools ('-' lê do stdin).")
    p.add_argument("--account-name", default="default",
                   help="Nome da conta a salvar (padrão: default).")
    _add_common(p)
    p.set_defaults(func=auth_cmds.cmd_login_cookie)

    p = sub.add_parser("whoami", help="Mostra a sessão ativa e valida a autenticação.")
    _add_common(p)
    p.set_defaults(func=auth_cmds.cmd_whoami)

    p = sub.add_parser("logout", help="Remove a sessão salva de uma conta.")
    _add_common(p)
    p.set_defaults(func=auth_cmds.cmd_logout)

    p = sub.add_parser("accounts", help="Lista contas ou troca a ativa.")
    asub = p.add_subparsers(dest="accounts_action")
    alist = asub.add_parser("list", help="Lista contas salvas.")
    _add_common(alist)
    ause = asub.add_parser("use", help="Define a conta ativa.")
    ause.add_argument("name")
    _add_common(ause)
    _add_common(p)
    p.set_defaults(func=auth_cmds.cmd_accounts, accounts_action="list")

    # --- áreas do portal (dirigidas pelo mapa em endpoints.SCREENS) ---
    for name, spec in endpoints.SCREENS.items():
        p = sub.add_parser(name, help=spec.get("help", name))
        p.add_argument("--html", action="store_true", help="Retorna o HTML cru do screen.")
        p.add_argument("--text", action="store_true", help="Força extração de texto visível.")
        _add_common(p)
        p.set_defaults(func=portal_cmds.make(name))

    # --- raw ---
    p = sub.add_parser("raw", help="Acesso bruto a qualquer endpoint.")
    rsub = p.add_subparsers(dest="raw_action", required=True)

    rg = rsub.add_parser("get", help="GET em um path.")
    rg.add_argument("path")
    rg.add_argument("--host", default=DEFAULT_HOST,
                    help=f"Host (padrão: {DEFAULT_HOST}; ex.: {HOST_SEREDUC}).")
    _add_common(rg)
    rg.set_defaults(func=raw_cmds.cmd_raw_get)

    rp = rsub.add_parser("post", help="POST JSON em um path.")
    rp.add_argument("path")
    rp.add_argument("--host", default=DEFAULT_HOST, help=f"Host (padrão: {DEFAULT_HOST}).")
    rp.add_argument("--data", help="Corpo JSON: string, @arquivo.json, ou '-' (stdin).")
    _add_common(rp)
    rp.set_defaults(func=raw_cmds.cmd_raw_post)

    rs = rsub.add_parser("screenservice", help="Chama um screenservice OutSystems.")
    rs.add_argument("ref", help="<Module>/<Block>/<Action>")
    rs.add_argument("--host", default=HOST_SEREDUC, help=f"Host (padrão: {HOST_SEREDUC}).")
    rs.add_argument("--input", help="inputParameters JSON: string, @arquivo, ou '-'.")
    rs.add_argument("--view", help="viewName (ex.: MainFlow.Tela).")
    rs.add_argument("--module-version", help="versionInfo.moduleVersion.")
    rs.add_argument("--api-version", help="versionInfo.apiVersion.")
    rs.add_argument("--csrf", help="X-CSRFToken, se exigido.")
    _add_common(rs)
    rs.set_defaults(func=raw_cmds.cmd_raw_screenservice)

    return parser


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    parser = build_parser()
    args = parser.parse_args(argv)
    # defaults p/ atributos comuns que podem faltar em subparsers aninhados
    for attr in ("account", "table"):
        if not hasattr(args, attr):
            setattr(args, attr, None)
    try:
        return args.func(args)
    except BrokenPipeError:
        return 0
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # rede/parse inesperados
        return error(f"{type(exc).__name__}: {exc}", 1)


if __name__ == "__main__":
    raise SystemExit(main())
