"""O que um handler recebe: os args parseados + o composition root."""

from dataclasses import dataclass

from nassaucli.cli.container import Container


@dataclass(frozen=True)
class Context:
    args: object  # argparse.Namespace
    c: Container
