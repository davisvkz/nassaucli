"""nassau — CLI do Portal do Aluno UNINASSAU.

Saída JSON por padrão (pipeável a `jq`); use --table para leitura humana.
Autenticação por reuso dos cookies do navegador (`login-cookie`).
"""

import sys

from nassaucli.cli.container import Container
from nassaucli.cli.context import Context
from nassaucli.cli.errors import GENERIC, CliError
from nassaucli.cli.parser import build_parser as _build_parser
from nassaucli.cli.registry import ROOT
from nassaucli.cli.spec import Result
from nassaucli.output import emit, error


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
    spec = getattr(args, "_spec", None)
    ctx = Context(args=args, c=Container.build(args))
    try:
        outcome = args.func(ctx)
    except BrokenPipeError:
        return 0
    except KeyboardInterrupt:
        return 130
    except CliError as exc:
        return error(str(exc), exc.code)
    except Exception as exc:  # rede/parse inesperados
        policy = spec.policy if spec is not None else GENERIC
        hit = policy.match(exc)
        if hit is None:
            return error(f"{type(exc).__name__}: {exc}", 1)
        return error(hit.message(exc), hit.code)

    # Handler "estilo antigo" (ainda em migração): já chamou emit()/error()
    # sozinho e devolveu o exit code diretamente — nada mais a fazer.
    if isinstance(outcome, int):
        return outcome

    result = Result.of(outcome)
    if result.emit:
        emit(result.payload, table=args.table)
    return result.code


if __name__ == "__main__":
    raise SystemExit(main())
