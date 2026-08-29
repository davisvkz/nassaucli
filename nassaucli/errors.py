"""`CliError`: erro de validação/uso levantado por um handler, carregando seu
próprio exit code.

Fica no nível superior do pacote, não em `nassaucli/cli/errors.py`, pelo
mesmo motivo de `nassaucli/render.py`: `nassaucli/commands/*.py` precisa
levantar `CliError` diretamente, e é importado por `nassaucli.cli.registry`
(que monta a árvore de comandos) — se `CliError` morasse em
`nassaucli.cli.errors`, um handler importando de lá disparia a inicialização
do pacote `nassaucli.cli` (que importa `nassaucli.commands.*` de volta,
ainda incompleto) — um import circular real.
"""


class CliError(Exception):
    def __init__(self, message: str, code: int):
        super().__init__(message)
        self.code = code
