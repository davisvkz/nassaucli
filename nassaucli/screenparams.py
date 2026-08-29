"""Resolve parâmetros dinâmicos exigidos por alguns paths de `endpoints.SCREENS`.

`ConsultaValorDisciplina` e `LinkFromCoexistence` (segunda chamada) exigem
`CursoEdicao`/`PeriodoLetivo`/`CodColigada`/`IDHABILITACAOFILIAL`/`IDPERLET` na
query string. Esses valores são por aluno e não podem ser hardcodados — vêm
dos próprios links renderizados na home (`MeuCursoHome.aspx`).
"""

import re

# Mesmo path de disciplinas.MEU_CURSO_PATH (e de menu.MENU_PATH) — repetido
# aqui de propósito, não importado: este módulo não sabe de argparse nem de
# `disciplinas.py` (que é uma "feature", não infra) — importar de lá criaria
# a mesma inversão de camadas que motivou este passo da migração. Um path
# string é uma duplicação bem menor que um import de módulo inteiro.
MEU_CURSO_PATH = "/Aluno/MeuCursoHome.aspx"

_PARAM_RE = {
    "curso_edicao": re.compile(r"CursoEdicao=(\d+)"),
    "periodo": re.compile(r"PeriodoLetivo=([\w.]+)"),
    "coligada": re.compile(r"CodColigada=(\d+)"),
    "idhabilitacaofilial": re.compile(r"IDHABILITACAOFILIAL=(\d+)"),
    "idperlet": re.compile(r"IDPERLET=(\d+)"),
}


class ParamError(RuntimeError):
    pass


def contexto_curso(portal, overrides, *, cache):
    """{curso_edicao, periodo, coligada, idhabilitacaofilial, idperlet}.

    `overrides`: valores já resolvidos via --<flag>, um dict simples — quem
    chama decide como achar isso (hoje é `getattr(args, campo, None)` em
    `portal_cmds.py`, mas este módulo não precisa saber que existe um
    `argparse.Namespace`).

    `cache`: dict mutável injetado por quem chama (o Container, por conta
    ativa) — não é mais um global de módulo. Escopo de uma execução do CLI,
    como sempre foi na prática (o processo nunca vivia tempo suficiente pra
    o global "vazar" de verdade; agora isso é explícito em vez de acidental).
    """
    faltando = [k for k in _PARAM_RE if k not in overrides]
    if faltando:
        cache_key = portal.account
        if cache_key not in cache:
            html = portal.get(MEU_CURSO_PATH).text
            achado = {}
            for campo in faltando:
                m = _PARAM_RE[campo].search(html)
                if m:
                    achado[campo] = m.group(1)
            cache[cache_key] = achado
        overrides = {**cache[cache_key], **overrides}

    resultado = {}
    for campo in _PARAM_RE:
        valor = overrides.get(campo)
        if not valor:
            raise ParamError(
                f"Não consegui descobrir '{campo}' na home; passe "
                f"--{campo.replace('_', '-')} explicitamente."
            )
        resultado[campo] = valor
    return resultado


RESOLVERS = {
    "contexto_curso": contexto_curso,
}


def resolver(nome):
    if nome not in RESOLVERS:
        raise ParamError(f"Resolver '{nome}' desconhecido.")
    return RESOLVERS[nome]
