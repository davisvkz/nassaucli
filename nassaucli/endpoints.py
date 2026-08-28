"""Mapa de screens do Portal do Aluno (OutSystems Traditional Web, módulo `Aluno`).

Descoberto navegando o portal com a sessão do usuário. Cada screen é uma página
`.aspx` sob `/Aluno/` no host `aluno.uninassau.edu.br`. `strategy` indica como
`extract.py` deve transformar o HTML em JSON. Este módulo é isolado de propósito:
quando o portal muda, só ele precisa de ajuste.
"""

from nassaucli.constants import HOST_ALUNO

# nome-do-comando -> {path, strategy, host, help}
SCREENS = {
    "home": {
        "path": "/aluno/IDP_ROUTE_LOGIN_ALUNO3.aspx",
        "strategy": "text",
        "help": "Painel inicial (Meu Curso): avisos, notas e frequência resumidas.",
    },
    "perfil": {
        "path": "/Aluno/MeusDados.aspx",
        "strategy": "fields",
        "help": "Dados cadastrais do aluno (nome, CPF, contato, endereço).",
    },
    "grade": {
        "path": "/Aluno/SobreOCurso.aspx",
        "strategy": "tables",
        "help": "Matriz curricular do curso (disciplinas por período, código, carga).",
    },
    "horario": {
        "path": "/Aluno/QuadroDeHorario.aspx",
        "strategy": "auto",
        "help": "Quadro de horários das aulas.",
    },
    "financeiro": {
        "path": "/Aluno/LinkTelaPagamentos.aspx",
        "strategy": "auto",
        "help": "Financeiro / pagamentos / boletos.",
    },
    "biblioteca": {
        "path": "/Aluno/MinhaBiblioteca.aspx",
        "strategy": "auto",
        "help": "Minha Biblioteca.",
    },
    "renovacao": {
        "path": "/Aluno/TelaRenovacao.aspx?Inclusao=True",
        "strategy": "auto",
        "help": "Renovação de matrícula.",
    },
}

DEFAULT_HOST = HOST_ALUNO


def get(name: str):
    if name not in SCREENS:
        raise KeyError(
            f"Screen '{name}' não mapeado. Conhecidos: {', '.join(sorted(SCREENS))}. "
            "Use `nassau raw get <path>` para qualquer outra página."
        )
    return SCREENS[name]
