"""Comandos de área do portal: buscam um screen real e extraem os dados p/ JSON.

Cada comando é dirigido pelo mapa em `endpoints.py`. `--html` devolve o HTML
cru; `--text` força extração de texto visível. Nunca inventa dados: se o screen
redireciona/erra, reporta o status.
"""

from nassaucli import endpoints, extract
from nassaucli.auth import NoSessionError, get_client
from nassaucli.output import emit, error
from nassaucli.transport import AuthExpiredError, TransportError


def run_screen(name, args):
    try:
        spec = endpoints.get(name)
    except KeyError as exc:
        return error(str(exc), 5)

    try:
        portal = get_client(args.account, host=endpoints.DEFAULT_HOST)
        resp = portal.get(spec["path"])
    except NoSessionError as exc:
        return error(str(exc), 3)
    except (TransportError, AuthExpiredError) as exc:
        return error(str(exc), 4)

    html = resp.text
    if getattr(args, "html", False):
        emit({"screen": name, "url": str(resp.url), "status": resp.status_code, "html": html},
             table=args.table)
        return 0

    strategy = "text" if getattr(args, "text", False) else spec.get("strategy", "auto")
    data = extract.extract(html, strategy=strategy)
    data["screen"] = name
    data["url"] = str(resp.url)
    emit(data, table=args.table)
    return 0


def make(name):
    def _cmd(args):
        return run_screen(name, args)
    return _cmd


cmd_home = make("home")
cmd_perfil = make("perfil")
cmd_grade = make("grade")
cmd_horario = make("horario")
cmd_financeiro = make("financeiro")
cmd_biblioteca = make("biblioteca")
cmd_renovacao = make("renovacao")
