"""nassau — CLI do Portal do Aluno UNINASSAU.

Ponto de entrada público do pacote `cli`. `main`/`build_parser` continuam
aqui para não quebrar `nassaucli.cli:main` (o entry point declarado em
pyproject.toml) nem `from nassaucli.cli import build_parser` (usado pelos
testes, inclusive o snapshot de superfície em `tests/test_cli_surface.py`).
"""

from nassaucli.cli.app import build_parser, main

__all__ = ["build_parser", "main"]
