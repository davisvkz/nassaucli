"""Resolve parâmetros dinâmicos exigidos por alguns paths de `endpoints.SCREENS`.

`ConsultaValorDisciplina` e `LinkFromCoexistence` (segunda chamada) exigem
`CursoEdicao`/`PeriodoLetivo`/`CodColigada`/`IDHABILITACAOFILIAL`/`IDPERLET` na
query string. Esses valores são por aluno e não podem ser hardcodados — vêm
dos próprios links renderizados na home (`MeuCursoHome.aspx`).
"""

import re

from nassaucli.disciplinas import MEU_CURSO_PATH

_PARAM_RE = {
    "curso_edicao": re.compile(r"CursoEdicao=(\d+)"),
    "periodo": re.compile(r"PeriodoLetivo=([\w.]+)"),
    "coligada": re.compile(r"CodColigada=(\d+)"),
    "idhabilitacaofilial": re.compile(r"IDHABILITACAOFILIAL=(\d+)"),
    "idperlet": re.compile(r"IDPERLET=(\d+)"),
}

_cache = {}


class ParamError(RuntimeError):
    pass


def _flag_overrides(args, campos):
    """Valores passados via --<flag> (args.args em endpoints.SCREENS)."""
    out = {}
    for campo in campos:
        val = getattr(args, campo, None)
        if val:
            out[campo] = val
    return out


def contexto_curso(portal, args):
    """{curso_edicao, periodo, coligada, idhabilitacaofilial, idperlet}."""
    overrides = _flag_overrides(args, _PARAM_RE.keys())
    faltando = [k for k in _PARAM_RE if k not in overrides]
    if faltando:
        cache_key = portal.account
        if cache_key not in _cache:
            html = portal.get(MEU_CURSO_PATH).text
            achado = {}
            for campo in faltando:
                m = _PARAM_RE[campo].search(html)
                if m:
                    achado[campo] = m.group(1)
            _cache[cache_key] = achado
        overrides = {**_cache[cache_key], **overrides}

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
