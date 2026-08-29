"""`nassau pagamentos` — financeiro além da leitura simples de `nassau financeiro`."""

from nassaucli import pagamentos as pagamentos_mod
from nassaucli.constants import HOST_ALUNO
from nassaucli.endpoints import get as get_screen
from nassaucli.errors import CliError


def _html_atual(portal):
    path = get_screen("financeiro")["path"]
    return portal.get(path, host=HOST_ALUNO).text


def cmd_listar(ctx):
    portal = ctx.c.portal()
    html = _html_atual(portal)
    return {"cobrancas": pagamentos_mod.cobrancas(html)}


def cmd_pix(ctx):
    args = ctx.args
    try:
        indice = int(args.indice)
    except ValueError as exc:
        raise CliError(f"indice deve ser um número (1-based); recebi {args.indice!r}.", 2) from exc
    portal = ctx.c.portal()
    html = _html_atual(portal)
    return pagamentos_mod.pix(portal, html, indice, confirmar=args.confirmar)
