"""`CliError`/`UnidadeNaoEncontrada`: exceções que `nassaucli/commands/*.py`
precisa levantar diretamente.

Ficam no nível superior do pacote, não em `nassaucli/cli/errors.py`, pelo
mesmo motivo de `nassaucli/render.py`: `nassaucli/commands/*.py` é
importado por `nassaucli.cli.registry` (que monta a árvore de comandos) —
se estas classes morassem em `nassaucli.cli.errors`, um handler importando
de lá disparia a inicialização do pacote `nassaucli.cli` (que importa
`nassaucli.commands.*` de volta, ainda incompleto) — um import circular
real. `nassaucli.cli.errors` reexporta as duas para uso em `ErrorPolicy`.
"""

from nassaucli.ava import AVAError


class CliError(Exception):
    def __init__(self, message: str, code: int):
        super().__init__(message)
        self.code = code


class UnidadeNaoEncontrada(AVAError):
    """Preserva o exit code 5 de `ava baixar --unidade <inexistente>`."""
