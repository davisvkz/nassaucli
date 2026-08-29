"""Comandos de área do portal: buscam um screen real e extraem os dados p/ JSON.

Cada comando é dirigido pelo mapa em `endpoints.py`. `--html` devolve o HTML
cru; `--text` força extração de texto visível. Nunca inventa dados: se o screen
redireciona/erra, reporta o status.
"""

from urllib.parse import urlsplit

from nassaucli import endpoints, extract
from nassaucli.errors import CliError


def run_screen(name, ctx):
    args = ctx.args
    try:
        spec = endpoints.get(name)
    except KeyError as exc:
        raise CliError(str(exc), 5) from exc

    host = spec.get("host", endpoints.DEFAULT_HOST)
    path = spec["path"]

    portal = ctx.c.portal(host=host)

    if spec.get("resolver"):
        from nassaucli import screenparams
        # screenparams não sabe de argparse.Namespace — monta o dict de
        # overrides aqui (única camada que tem o direito de tocar `args`) a
        # partir dos --<flag> declarados pra este screen em endpoints.SCREENS.
        campos = [flag.replace("-", "_") for flag in spec.get("args", ())]
        overrides = {c: getattr(args, c, None) for c in campos if getattr(args, c, None)}
        params = screenparams.resolver(spec["resolver"])(
            portal, overrides, cache=ctx.c.screen_param_cache
        )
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
    def _cmd(ctx):
        return run_screen(name, ctx)
    return _cmd
