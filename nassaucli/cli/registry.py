"""A árvore de comandos inteira, declarada uma vez.

`ROOT` mantém a ORDEM de declaração de hoje — subcomando é observável em
`nassau --help` — e é gerada a partir de `endpoints.SCREENS` exatamente como
`cli.py` fazia antes: telas sem `group` viram comando na raiz; telas com
`group` entram sob um subparser criado na posição da PRIMEIRA ocorrência
daquele grupo (hoje só "legado", entre "segunda-chamada" e "notas").
"""

from nassaucli import endpoints
from nassaucli.cli import errors as policies
from nassaucli.cli.spec import ArgSpec, CommandSpec, GroupSpec
from nassaucli.commands import (
    auth_cmds,
    ava_cmds,
    doc_cmds,
    menu_cmds,
    notas_cmds,
    portal_cmds,
    raw_cmds,
)
from nassaucli.constants import DEFAULT_HOST, HOST_SEREDUC

# --- flags repetidos, compartilhados só onde o texto de help é byte-idêntico
# (há 4 variantes de --pausa e 2 de --paginas com helps diferentes) ---

PAUSA_REQUESTS = ArgSpec(
    "--pausa", type=float, default=0.8,
    help="Segundos entre requests ao portal (padrão: 0.8).",
)
PAUSA_DOWNLOADS = ArgSpec(
    "--pausa", type=float, default=0.8,
    help="Segundos entre downloads com --tudo (padrão: 0.8).",
)
PAUSA_TROCAS = ArgSpec(
    "--pausa", type=float, default=0.8,
    help="Segundos entre trocas de disciplina (padrão: 0.8).",
)
PAUSA_SIMPLES = ArgSpec("--pausa", type=float, default=0.8, help="Segundos entre requests.")
PAGINAS_DISCS = ArgSpec(
    "--paginas", type=int, default=8,
    help="Máximo de páginas da lista de disciplinas (padrão: 8).",
)
PAGINAS_LISTA = ArgSpec(
    "--paginas", type=int, default=8,
    help="Máximo de páginas da lista a percorrer (padrão: 8).",
)


# --- auth ---

AUTH_COMMANDS = (
    CommandSpec(
        name="login-cookie",
        help="Importa a sessão logada do navegador.",
        handler=auth_cmds.cmd_login_cookie,
        policy=policies.LOGIN,
        args=(
            ArgSpec(
                "--browser", default="chromium",
                choices=["chromium", "chrome", "brave", "edge"],
                help="Navegador de origem dos cookies (padrão: chromium).",
            ),
            ArgSpec(
                "--cookie-header", nargs="?", const="-", default=None,
                help="Alternativa: cole o header Cookie do DevTools ('-' lê do stdin).",
            ),
            ArgSpec(
                "--account-name", default="default",
                help="Nome da conta a salvar (padrão: default).",
            ),
        ),
    ),
    CommandSpec(
        name="whoami",
        help="Mostra a sessão ativa e valida a autenticação.",
        handler=auth_cmds.cmd_whoami,
        policy=policies.WHOAMI,
    ),
    CommandSpec(
        name="logout",
        help="Remove a sessão salva de uma conta.",
        handler=auth_cmds.cmd_logout,
    ),
    GroupSpec(
        name="accounts",
        help="Lista contas ou troca a ativa.",
        dest="accounts_action",
        required=False,
        common=True,
        handler=auth_cmds.cmd_accounts,
        defaults={"accounts_action": "list"},
        commands=(
            CommandSpec(name="list", help="Lista contas salvas.", handler=None),
            CommandSpec(
                name="use", help="Define a conta ativa.", handler=None,
                args=(ArgSpec("name"),),
            ),
        ),
    ),
)


# --- áreas do portal (dirigidas pelo mapa em endpoints.SCREENS) ---

def _screen_command_spec(key, spec):
    cmd = spec.get("cmd", key)
    args = [
        ArgSpec("--html", action="store_true", help="Retorna o HTML cru do screen."),
        ArgSpec("--text", action="store_true", help="Força extração de texto visível."),
    ]
    for flag in spec.get("args", ()):
        args.append(
            ArgSpec(f"--{flag}", help=f"Sobrescreve {flag} (padrão: descoberto na home).")
        )
    return CommandSpec(
        name=cmd,
        help=spec.get("help", cmd),
        handler=portal_cmds.make(key),
        args=tuple(args),
        policy=policies.SCREEN,
    )


def _screen_nodes():
    """Réplica de `_alvo_screen`: cada `group` vira um `GroupSpec` inserido na
    posição da sua primeira ocorrência ao percorrer `endpoints.SCREENS`."""
    nodes = []
    group_start = {}
    group_children = {}
    for key, spec in endpoints.SCREENS.items():
        cmd_spec = _screen_command_spec(key, spec)
        group = spec.get("group")
        if not group:
            nodes.append(cmd_spec)
            continue
        if group not in group_children:
            group_children[group] = []
            group_start[group] = len(nodes)
            nodes.append(None)  # placeholder até fechar a lista de filhos
        group_children[group].append(cmd_spec)
    for group, idx in group_start.items():
        nodes[idx] = GroupSpec(
            name=group,
            help=endpoints.GRUPOS.get(group, group),
            dest=f"{group}_action",
            commands=tuple(group_children[group]),
        )
    return tuple(nodes)


# --- notas (extraídas dos cards de disciplina da home; sem tela dedicada) ---

NOTAS = CommandSpec(
    name="notas",
    help="Notas por disciplina (avaliações e média da turma).",
    handler=notas_cmds.cmd_notas,
    policy=policies.NOTAS,
    args=(
        ArgSpec("--disciplina", help="Filtra por nome (ou trecho), tolerante a acento/caixa."),
        PAGINAS_DISCS,
        PAUSA_REQUESTS,
    ),
)


# --- documentos (declarações e histórico, de /portalaluno/Relatorios.aspx) ---

DOCUMENTOS = GroupSpec(
    name="documentos",
    help="Declarações e histórico acadêmico (em PDF).",
    dest="documentos_action",
    commands=(
        CommandSpec(
            name="listar", help="Lista os documentos disponíveis agora.",
            handler=doc_cmds.cmd_listar,
            policy=policies.DOC_LIST,
        ),
        CommandSpec(
            name="baixar", help="Baixa um documento (ou --tudo).",
            handler=doc_cmds.cmd_baixar,
            policy=policies.DOC_GET,
            args=(
                ArgSpec("chave", nargs="?", help="Slug do catálogo ou o texto do link."),
                ArgSpec(
                    "--tudo", action="store_true",
                    help="Baixa todos os documentos do catálogo.",
                ),
                ArgSpec(
                    "--saida", default="./documentos",
                    help="Pasta de saída (padrão: ./documentos).",
                ),
                PAUSA_DOWNLOADS,
            ),
        ),
    ),
)


# --- menu (itens do portal só acessíveis por postback) ---

MENU = GroupSpec(
    name="menu",
    help="Itens do menu do portal (documentos, chamados, etc).",
    dest="menu_action",
    commands=(
        CommandSpec(
            name="listar", help="Lista os itens do menu disponíveis agora.",
            handler=menu_cmds.cmd_listar,
            policy=policies.MENU_LISTAR,
        ),
        CommandSpec(
            name="abrir",
            help='Abre um item do menu pelo rótulo (ex.: "Meus documentos").',
            handler=menu_cmds.cmd_abrir,
            policy=policies.MENU_ABRIR,
            args=(
                ArgSpec("rotulo", help="Rótulo do item, como aparece em `nassau menu listar`."),
                ArgSpec("--saida", default="./menu", help="Pasta de saída se vier um arquivo."),
                ArgSpec(
                    "--confirmar", action="store_true",
                    help="Exigido para itens que mudam algo de verdade no portal.",
                ),
            ),
        ),
    ),
)


# --- raw ---

RAW = GroupSpec(
    name="raw",
    help="Acesso bruto a qualquer endpoint.",
    dest="raw_action",
    commands=(
        CommandSpec(
            name="get", help="GET em um path.", handler=raw_cmds.cmd_raw_get,
            policy=policies.RAW,
            args=(
                ArgSpec("path"),
                ArgSpec(
                    "--host", default=DEFAULT_HOST,
                    help=f"Host (padrão: {DEFAULT_HOST}; ex.: {HOST_SEREDUC}).",
                ),
            ),
        ),
        CommandSpec(
            name="post", help="POST JSON em um path.", handler=raw_cmds.cmd_raw_post,
            policy=policies.RAW,
            args=(
                ArgSpec("path"),
                ArgSpec("--host", default=DEFAULT_HOST, help=f"Host (padrão: {DEFAULT_HOST})."),
                ArgSpec("--data", help="Corpo JSON: string, @arquivo.json, ou '-' (stdin)."),
            ),
        ),
        CommandSpec(
            name="screenservice", help="Chama um screenservice OutSystems.",
            handler=raw_cmds.cmd_raw_screenservice,
            policy=policies.RAW,
            args=(
                ArgSpec("ref", help="<Module>/<Block>/<Action>"),
                ArgSpec("--host", default=HOST_SEREDUC, help=f"Host (padrão: {HOST_SEREDUC})."),
                ArgSpec("--input", help="inputParameters JSON: string, @arquivo, ou '-'."),
                ArgSpec("--view", help="viewName (ex.: MainFlow.Tela)."),
                ArgSpec("--module-version", help="versionInfo.moduleVersion."),
                ArgSpec("--api-version", help="versionInfo.apiVersion."),
                ArgSpec("--csrf", help="X-CSRFToken, se exigido."),
            ),
        ),
    ),
)


# --- ava (sala de aula virtual — Ser Connect) ---

AVA = GroupSpec(
    name="ava",
    help="Sala de aula virtual (AVA / Ser Connect).",
    dest="ava_action",
    commands=(
        CommandSpec(
            name="login", help="Autentica no AVA e mostra a disciplina atual.",
            handler=ava_cmds.cmd_login,
            policy=policies.AVA,
        ),
        CommandSpec(
            name="disciplina", help="Disciplina atual (árvore de conteúdo).",
            handler=ava_cmds.cmd_disciplina,
            policy=policies.AVA,
            args=(ArgSpec("--light", action="store_true", help="Versão enxuta (sem a árvore)."),),
        ),
        CommandSpec(
            name="unidades", help="Lista as unidades da disciplina atual.",
            handler=ava_cmds.cmd_unidades,
            policy=policies.AVA,
        ),
        CommandSpec(
            name="conteudo",
            help="Lista conteúdos (vídeos/arquivos); --unidade p/ detalhe.",
            handler=ava_cmds.cmd_conteudo,
            policy=policies.AVA,
            args=(ArgSpec("--unidade", help="UUID da unidade para listar vídeos/SCORM."),),
        ),
        CommandSpec(
            name="progresso", help="Progresso na disciplina.",
            handler=ava_cmds.cmd_progresso, policy=policies.AVA,
        ),
        CommandSpec(
            name="professores", help="Professores/mediadores da disciplina.",
            handler=ava_cmds.cmd_professores,
            policy=policies.AVA,
        ),
        CommandSpec(
            name="calendario", help="Resumo do calendário.",
            handler=ava_cmds.cmd_calendario, policy=policies.AVA,
            args=(ArgSpec("--data", help="start_date (YYYY-MM-DD)."),),
        ),
        CommandSpec(
            name="tutoriais", help="Tutoriais.",
            handler=ava_cmds.cmd_tutoriais, policy=policies.AVA,
        ),
        CommandSpec(
            name="weblinks", help="Weblinks da disciplina.",
            handler=ava_cmds.cmd_weblinks, policy=policies.AVA,
        ),
        CommandSpec(
            name="raw", help="GET cru em um path da API de conteúdo do AVA.",
            handler=ava_cmds.cmd_raw,
            policy=policies.AVA,
            args=(ArgSpec("path", help="ex.: /discipline  ou  /units/<uuid>"),),
        ),
        CommandSpec(
            name="disciplinas",
            help="Lista as disciplinas matriculadas no semestre (via portal).",
            handler=ava_cmds.cmd_disciplinas,
            policy=policies.AVA,
            args=(PAGINAS_LISTA, PAUSA_REQUESTS),
        ),
        CommandSpec(
            name="trocar", help="Troca a disciplina atual do AVA pelo nome.",
            handler=ava_cmds.cmd_trocar,
            policy=policies.AVA,
            args=(
                ArgSpec(
                    "nome",
                    help="Nome (ou trecho) da disciplina, como aparece no portal.",
                ),
                PAUSA_SIMPLES,
            ),
        ),
        CommandSpec(
            name="baixar",
            help="Baixa vídeos (MP4) e arquivos (PDF/ebook) para uma pasta.",
            handler=ava_cmds.cmd_baixar,
            policy=policies.AVA_DOWNLOAD,
            args=(
                ArgSpec("--unidade", help="UUID da unidade a baixar."),
                ArgSpec(
                    "--tudo", action="store_true",
                    help="Baixa todas as unidades da disciplina.",
                ),
                ArgSpec(
                    "--todas-disciplinas", action="store_true",
                    help="Baixa TODAS as disciplinas matriculadas (troca a atual no portal).",
                ),
                ArgSpec(
                    "--disciplina", action="append", metavar="NOME",
                    help="Com --todas-disciplinas: só as que casam com NOME (repetível).",
                ),
                PAGINAS_DISCS,
                PAUSA_TROCAS,
                ArgSpec(
                    "--tipo", choices=["video", "arquivo", "scorm", "todos"], default="todos",
                    help="O que baixar (padrão: todos).",
                ),
                ArgSpec("--saida", default="./aulas", help="Pasta de saída (padrão: ./aulas)."),
                ArgSpec(
                    "--quality", default="max",
                    help="Resolução do vídeo: max|1080p|720p|480p.",
                ),
            ),
        ),
    ),
)


ROOT = AUTH_COMMANDS + _screen_nodes() + (NOTAS, DOCUMENTOS, MENU, RAW, AVA)
