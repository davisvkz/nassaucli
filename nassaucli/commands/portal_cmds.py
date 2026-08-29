"""Comandos de área do portal: buscam um screen real e extraem os dados p/ JSON.

Cada comando é dirigido pelo mapa em `endpoints.py`. `--html` devolve o HTML
cru; `--text` força extração de texto visível. Nunca inventa dados: se o screen
redireciona/erra, reporta o status.
"""

from urllib.parse import urlsplit

from nassaucli import endpoints, extract
from nassaucli.auth import NoSessionError, get_client
from nassaucli.output import emit, error
from nassaucli.transport import AuthExpiredError, TransportError


def run_screen(name, args):
    try:
        spec = endpoints.get(name)
    except KeyError as exc:
        return error(str(exc), 5)

    host = spec.get("host", endpoints.DEFAULT_HOST)
    path = spec["path"]

    try:
        portal = get_client(args.account, host=host)

        if spec.get("resolver"):
            from nassaucli import screenparams
            try:
                params = screenparams.resolver(spec["resolver"])(portal, args)
            except screenparams.ParamError as exc:
                return error(str(exc), 5)
            path = path.format(**params)

        resp = portal.get(path, host=host)
    except NoSessionError as exc:
        return error(str(exc), 3)
    except (TransportError, AuthExpiredError) as exc:
        return error(str(exc), 4)

    html = resp.text
    cmd = spec.get("cmd", name)

    quer_bruto = getattr(args, "html", False) or getattr(args, "text", False)
    if spec.get("externo") and not quer_bruto:
        final_host = urlsplit(str(resp.url)).netloc
        if final_host and final_host != host:
            emit({
                "screen": cmd,
                "url": str(resp.url),
                "status": resp.status_code,
                "host_externo": final_host,
                "nota": "Tela redireciona para fora do portal; use --html/--text para o conteúdo.",
            }, table=args.table)
            return 0

    if getattr(args, "html", False):
        emit({"screen": cmd, "url": str(resp.url), "status": resp.status_code, "html": html},
             table=args.table)
        return 0

    strategy = "text" if getattr(args, "text", False) else spec.get("strategy", "auto")
    data = extract.extract(html, strategy=strategy)
    data["screen"] = cmd
    data["url"] = str(resp.url)
    emit(data, table=args.table)
    return 0


def make(name):
    def _cmd(args):
        return run_screen(name, args)
    return _cmd
