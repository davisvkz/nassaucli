"""nassau — CLI do Portal do Aluno UNINASSAU.

Saída JSON por padrão (pipeável a `jq`); use --table para leitura humana.
Autenticação por reuso dos cookies do navegador (`login-cookie`).
"""

import sys

from nassaucli.cli.parser import build_parser as _build_parser
from nassaucli.cli.registry import ROOT
from nassaucli.output import error


def build_parser():
    return _build_parser(ROOT)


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
