"""Comandos de área do portal: buscam um screen real e extraem os dados p/ JSON.

Cada comando é dirigido pelo mapa em `endpoints.py`. `--html` devolve o HTML
cru; `--text` força extração de texto visível. Nunca inventa dados: se o screen
redireciona/erra, reporta o status.
"""

from urllib.parse import urlsplit

from nassaucli import endpoints, extract
from nassaucli.auth import get_client
from nassaucli.errors import CliError


def run_screen(name, args):
    try:
        spec = endpoints.get(name)
    except KeyError as exc:
        raise CliError(str(exc), 5) from exc

    host = spec.get("host", endpoints.DEFAULT_HOST)
    path = spec["path"]

    portal = get_client(args.account, host=host)

    if spec.get("resolver"):
        from nassaucli import screenparams
        params = screenparams.resolver(spec["resolver"])(portal, args)
        path = path.format(**params)

    resp = portal.get(path, host=host)

    html = resp.text
    cmd = spec.get("cmd", name)

    quer_bruto = getattr(args, "html", False) or getattr(args, "text", False)
    if spec.get("externo") and not quer_bruto:
        final_host = urlsplit(str(resp.url)).netloc
        if final_host and final_host != host:
            return {
                "screen": cmd,
                "url": str(resp.url),
                "status": resp.status_code,
                "host_externo": final_host,
                "nota": "Tela redireciona para fora do portal; use --html/--text para o conteúdo.",
            }

    if getattr(args, "html", False):
        return {"screen": cmd, "url": str(resp.url), "status": resp.status_code, "html": html}

    strategy = "text" if getattr(args, "text", False) else spec.get("strategy", "auto")
    data = extract.extract(html, strategy=strategy)
    data["screen"] = cmd
    data["url"] = str(resp.url)
    return data


def make(name):
    def _cmd(args):
        return run_screen(name, args)
    return _cmd
