"""Mapa de screens do Portal do Aluno (OutSystems Traditional Web).

Descoberto navegando o portal com a sessão do usuário. `strategy` indica como
`extract.py` deve transformar o HTML em JSON. Este módulo é isolado de
propósito: quando o portal muda, só ele precisa de ajuste.

Cada entrada é `{path, strategy, help, ...}`. Campos opcionais:

- `host`      — host do request (padrão: `HOST_ALUNO`).
- `group`     — `None` (comando na raiz) ou o nome de um grupo em `GRUPOS`
                (hoje só `"legado"`, para o portal antigo `/portalaluno/`).
                A chave do dict precisa ser globalmente única em `SCREENS`;
                quando dois grupos têm uma tela de mesmo nome de exibição
                (ex.: "home"), a chave do dict usa o prefixo `"<grupo>."` e
                `cmd` guarda o nome curto exibido em `nassau <grupo> <cmd>`.
- `cmd`       — nome do subcomando exibido (padrão: a própria chave).
- `resolver`  — nome de uma função em `screenparams.RESOLVERS` que resolve
                placeholders `{...}` no `path` (ex.: `{curso_edicao}`).
- `args`      — flags `--<flag>` que sobrescrevem os placeholders resolvidos.
- `externo`   — `True` quando a tela redireciona para fora do host do portal
                (ex.: middleware de biblioteca); nesse caso `portal_cmds`
                relata o host externo em vez de tentar extrair conteúdo dele.

Paths sondados ao vivo que NÃO entram aqui (evita re-sondagem):
`/Aluno/Calendario.aspx` e `/Aluno/MatrizCurricular.aspx` respondem 200 mas
são esqueletos vazios de um portal novo (`Template_Satin`) ainda não
lançado — o menu que eles trazem (Prova Colegiada, Vagas, Biblioteca Física,
Negociação de Débitos...) é só copy inerte, sem conteúdo carregado.
`/Aluno/ProvaColegiada.aspx` e `/Aluno/Enquete.aspx` redirecionam para a home
sem conteúdo próprio. `/PortalDoFormando/` devolve "Invalid Permissions"
nesta conta. `/Estagios/EstagioModeloDocumentos.aspx` devolveu >36 MB e
estourou timeout — ver docstring de `estagios.py`.

4ª rodada de varredura (navegador real, playwright): as 13 telas de `SCREENS`
que as 3 primeiras rodadas nunca tinham aberto num Chrome de verdade —
`IDP_ROUTE_LOGIN_ALUNO3`, `TelaRenovacao`, `DuvidasFrequentes`, `MeusDados`
(com `InicialStep=1`/`2`), `DispensaDeDisciplinasAluno/Solicitacao`,
`edicaomatriculaautosservico/edicaomatricula`, `ConsultaValordeDisciplina`,
`idprouter/LinkFromCoexistence` (segunda chamada) e as 5 telas do portal
legado (`Relatorios`, `AquisicoesRecentes`, `RecomendacaoProfessor`,
`ReservaRenovacao`, `AtualizaCadastro`) — foram varridas e **nenhuma dispara
XHR/JSON próprio**. `MeusDados` e `edicaomatricula` disparam um `OsAjax`
automático no carregamento (`Tab.setStep` / recálculo de "Estimativa de
valor"), mas é só reafirmar o estado que a query string já pediu no GET —
não é conteúdo extra, então não precisa do transporte `postback.osajax()`.
Também sem achado: cliques de leitura nas abas internas de
`LinkTelaPagamentos.aspx` ("Quitados") e `SobreOCurso.aspx` (período), e a
navegação dentro do SPA do AVA para `/profile`, `/notifications`, `/settings`
— rotas que nem existem no front (404 client-side); a API de conteúdo
(`/discipline/progress`, `/discipline/teachers`, `/tutorials`, `/weblinks`)
já está toda mapeada em `ava.py`. Conclusão: a superfície JSON do portal
segue sendo só `serapi.py` + o Ser Connect — não vale reabrir essas telas
numa 5ª rodada.
"""

from nassaucli.constants import HOST_ALUNO

GRUPOS = {
    "legado": "Portal antigo (/portalaluno/): relatórios, biblioteca, cadastro.",
}

# chave-no-dict -> {path, strategy, host, cmd, group, help, ...}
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
    # --- telas novas (portal atual) ---
    "disciplinas": {
        "path": "/Aluno/MeuCursoHome.aspx",
        "strategy": "auto",
        "help": "Disciplinas do semestre (a mesma tela usada por `ava disciplinas`).",
    },
    "atividades": {
        "path": "/Aluno/AtividadesComplementaresListagem.aspx",
        "strategy": "auto",
        "help": "Atividades complementares.",
    },
    "negociacao": {
        "path": "/Aluno/Negociacao.aspx",
        "strategy": "auto",
        "help": "Negociação de débitos (responsável financeiro, total em aberto).",
    },
    "certificados": {
        "path": "/Aluno/CertificadosDiplomas.aspx",
        "strategy": "auto",
        "help": "Diplomas e certificados já emitidos.",
    },
    "duvidas": {
        "path": "/Aluno/DuvidasFrequentes.aspx",
        "strategy": "text",
        "help": "Dúvidas frequentes.",
    },
    "dados-financeiros": {
        "path": "/Aluno/MeusDados.aspx?InicialStep=1",
        "strategy": "fields",
        "help": "Aba financeira dos dados cadastrais.",
    },
    "preferencias": {
        "path": "/Aluno/MeusDados.aspx?InicialStep=2",
        "strategy": "fields",
        "help": "Aba de preferências dos dados cadastrais.",
    },
    "bibvirtual": {
        "path": "/Aluno/BibliotecaVirtual.aspx",
        "strategy": "text",
        "externo": True,
        "help": "Biblioteca virtual (redireciona via SSO para um middleware externo).",
    },
    "dispensa": {
        "path": "/DispensaDeDisciplinasAluno/Solicitacao.aspx",
        "strategy": "auto",
        "help": "Formulário de dispensa de disciplinas (leitura; não envia nada).",
    },
    "edicao-matricula": {
        "path": "/edicaomatriculaautosservico/edicaomatricula.aspx",
        "strategy": "auto",
        "help": "Tela de inclusão/exclusão de disciplinas (leitura; não envia nada).",
    },
    "valores": {
        "path": "/ConsultaValordeDisciplina/ConsultaValorDisciplina.aspx"
                "?CursoEdicao={curso_edicao}&PeriodoLetivo={periodo}&CodColigada={coligada}",
        "strategy": "tables",
        "resolver": "contexto_curso",
        "args": ["curso-edicao", "periodo", "coligada"],
        "help": "Consulta de valor por disciplina (parâmetros descobertos na home).",
    },
    "segunda-chamada": {
        "path": "/idprouter/LinkFromCoexistence.aspx?CODCOLIGADA={coligada}"
                "&IDHABILITACAOFILIAL={idhabilitacaofilial}&IDPERLET={idperlet}"
                "&Page=SEGUNDACHAMADA",
        "strategy": "auto",
        "resolver": "contexto_curso",
        "args": ["coligada", "idhabilitacaofilial", "idperlet"],
        "help": "Tela de segunda chamada (parâmetros descobertos na home).",
    },
    # --- portal legado (/portalaluno/) ---
    "legado.home": {
        "cmd": "home",
        "group": "legado",
        "path": "/portalaluno/HomePage.aspx",
        "strategy": "text",
        "help": "Painel inicial do portal antigo.",
    },
    "legado.relatorios": {
        "cmd": "relatorios",
        "group": "legado",
        "path": "/portalaluno/Relatorios.aspx",
        "strategy": "text",
        "help": "Declarações e histórico acadêmico (use `nassau documentos` para baixar).",
    },
    "legado.aquisicoes": {
        "cmd": "aquisicoes",
        "group": "legado",
        "path": "/portalaluno/AquisicoesRecentes.aspx",
        "strategy": "auto",
        "help": "Aquisições recentes da biblioteca.",
    },
    "legado.recomendacao": {
        "cmd": "recomendacao",
        "group": "legado",
        "path": "/portalaluno/RecomendacaoProfessor.aspx",
        "strategy": "auto",
        "help": "Recomendações de livros do professor.",
    },
    "legado.reserva": {
        "cmd": "reserva",
        "group": "legado",
        "path": "/portalaluno/ReservaRenovacao.aspx",
        "strategy": "auto",
        "help": "Reservas e renovações de livros.",
    },
    "legado.cadastro": {
        "cmd": "cadastro",
        "group": "legado",
        "path": "/portalaluno/AtualizaCadastro.aspx",
        "strategy": "fields",
        "help": "Atualização de cadastro (leitura; não envia nada).",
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
