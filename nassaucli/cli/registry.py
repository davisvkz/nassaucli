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
    estagios_cmds,
    menu_cmds,
    notas_cmds,
    notificacoes_cmds,
    pagamentos_cmds,
    portal_cmds,
    raw_cmds,
    serapi_cmds,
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
        name="login",
        help="Importa a sessão logada do navegador.",
        handler=auth_cmds.cmd_login,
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
        ArgSpec(
            "--periodo",
            help='Período letivo (ex.: "2026.2"), da timeline da home; padrão: o atual.',
        ),
        ArgSpec(
            "--periodos", action="store_true",
            help="Só lista os períodos disponíveis na timeline (ignora as demais flags).",
        ),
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
        CommandSpec(
            name="comprovante-periodos",
            help="Períodos letivos com comprovante de renovação disponível.",
            handler=doc_cmds.cmd_comprovante_periodos,
            policy=policies.DOC_LIST,
        ),
        CommandSpec(
            name="comprovante",
            help="Baixa o comprovante de renovação de um período (padrão: o mais recente).",
            handler=doc_cmds.cmd_comprovante,
            policy=policies.DOC_GET,
            args=(
                ArgSpec("--periodo", help="Período letivo (ex.: 20262); padrão: o mais recente."),
                ArgSpec(
                    "--saida", default="./documentos",
                    help="Pasta de saída (padrão: ./documentos).",
                ),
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


# --- pagamentos (financeiro além da leitura simples de `nassau financeiro`) ---

PAGAMENTOS = GroupSpec(
    name="pagamentos",
    help='Financeiro além da leitura ("nassau financeiro" já traz A pagar + Pagos).',
    dest="pagamentos_action",
    commands=(
        CommandSpec(
            name="listar",
            help='Cobranças da aba "A pagar", numeradas (índice p/ `pagamentos pix`).',
            handler=pagamentos_cmds.cmd_listar,
            policy=policies.PORTAL,
        ),
        CommandSpec(
            name="pix",
            help="Código PIX copia-e-cola de uma cobrança (MUTANTE: gera uma cobrança real).",
            handler=pagamentos_cmds.cmd_pix,
            policy=policies.PAGAMENTOS_PIX,
            args=(
                ArgSpec(
                    "indice",
                    help='Índice da cobrança em "nassau financeiro --table" '
                         "(1-based, aba A pagar).",
                ),
                ArgSpec(
                    "--confirmar", action="store_true",
                    help="Exigido: dispara a geração de uma cobrança PIX real no financeiro.",
                ),
            ),
        ),
    ),
)


# --- estágios (/Estagios/, módulo próprio fora de /Aluno/) ---

ESTAGIOS = GroupSpec(
    name="estagios",
    help="Portal de estágios (processos e materiais de apoio).",
    dest="estagios_action",
    commands=(
        CommandSpec(
            name="listar",
            help="Lista de processos de estágio (vazia é resultado normal).",
            handler=estagios_cmds.cmd_listar,
            policy=policies.ESTAGIOS,
        ),
        CommandSpec(
            name="materiais",
            help="Materiais de apoio disponíveis (guia, modelos de documentos, FAQ).",
            handler=estagios_cmds.cmd_materiais,
            policy=policies.ESTAGIOS,
        ),
        CommandSpec(
            name="guia",
            help='Baixa "Baixe o guia de estágio!" em PDF.',
            handler=estagios_cmds.cmd_guia,
            policy=policies.ESTAGIOS,
            args=(
                ArgSpec(
                    "--saida", default="./estagios",
                    help="Pasta de saída (padrão: ./estagios).",
                ),
            ),
        ),
    ),
)


# --- notificações (sino + tela dedicada — achadas numa varredura de rede) ---

NOTIFICACOES = GroupSpec(
    name="notificacoes",
    help="Notificações do portal (sino da home + tela dedicada).",
    dest="notificacoes_action",
    commands=(
        CommandSpec(
            name="listar",
            help="Notificações da tela dedicada (vazia é resultado normal).",
            handler=notificacoes_cmds.cmd_listar,
            policy=policies.NOTIFICACOES,
        ),
        CommandSpec(
            name="sino",
            help="Abre o popup do sino da home (transporte OsAjax).",
            handler=notificacoes_cmds.cmd_sino,
            policy=policies.NOTIFICACOES,
        ),
    ),
)


# --- materiais (contadores por turma, host serapi.azurewebsites.net) ---

MATERIAIS = CommandSpec(
    name="materiais",
    help="Contadores de recado/material/Sway/Forms por turma (serapi.azurewebsites.net).",
    handler=serapi_cmds.cmd_materiais,
    policy=policies.SERAPI,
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
            name="whoami",
            help="Identidade autenticada no Ser Connect (alias, matrícula, e-mail).",
            handler=ava_cmds.cmd_whoami,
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
            name="desempenho",
            help="Notas por atividade avaliativa (AV1/AV2/AOL...) e pendências, via AVA.",
            handler=ava_cmds.cmd_desempenho, policy=policies.AVA,
        ),
        CommandSpec(
            name="progresso-geral",
            help="Progresso + professor principal de cada disciplina com conteúdo no AVA "
                 "(sem precisar trocar de disciplina).",
            handler=ava_cmds.cmd_progresso_geral, policy=policies.AVA,
        ),
        CommandSpec(
            name="calendario",
            help="Marcadores do calendário por dia (--de/--ate; padrão: mês corrente).",
            handler=ava_cmds.cmd_calendario, policy=policies.AVA,
            args=(
                ArgSpec("--de", help="start_date (YYYY-MM-DD); padrão: início do mês corrente."),
                ArgSpec("--ate", help="end_date (YYYY-MM-DD); padrão: fim do mês corrente."),
            ),
        ),
        CommandSpec(
            name="avaliacoes",
            help="Avaliações/provas (/calendar/assessments; --de/--ate, padrão: mês corrente).",
            handler=ava_cmds.cmd_avaliacoes, policy=policies.AVA,
            args=(
                ArgSpec("--de", help="start_date (YYYY-MM-DD); padrão: início do mês corrente."),
                ArgSpec("--ate", help="end_date (YYYY-MM-DD); padrão: fim do mês corrente."),
            ),
        ),
        CommandSpec(
            name="sofia",
            help="Link de acesso ao plano de estudos Sofia (LTI).",
            handler=ava_cmds.cmd_sofia, policy=policies.AVA,
        ),
        CommandSpec(
            name="mural",
            help="Avisos/recados do professor na disciplina atual (não é o fórum).",
            handler=ava_cmds.cmd_mural, policy=policies.AVA,
        ),
        CommandSpec(
            name="forum",
            help="Sem uuid: lista tópicos do fórum. Com uuid: tópico + respostas.",
            handler=ava_cmds.cmd_forum, policy=policies.AVA,
            args=(
                ArgSpec(
                    "uuid", nargs="?",
                    help="UUID do tópico a ver (de `ava forum`); omitido, lista os tópicos.",
                ),
                ArgSpec("--unidade", help="UUID da unidade (padrão: fórum geral da disciplina)."),
                ArgSpec("--busca", help="Filtro de texto no título/descrição."),
                ArgSpec("--pagina", type=int, default=1, help="Página (padrão: 1)."),
                ArgSpec("--limite", type=int, default=10, help="Itens por página (padrão: 10)."),
            ),
        ),
        CommandSpec(
            name="tutoriais", help="Tutoriais.",
            handler=ava_cmds.cmd_tutoriais, policy=policies.AVA,
        ),
        CommandSpec(
            name="weblinks",
            help="Resolve um link externo (uuid de folha WEBLINK/LTI, de `ava conteudo`).",
            handler=ava_cmds.cmd_weblinks, policy=policies.AVA,
            args=(ArgSpec("uuid", help="UUID da folha WEBLINK/LTI."),),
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


ROOT = AUTH_COMMANDS + _screen_nodes() + (
    NOTAS, DOCUMENTOS, MENU, PAGAMENTOS, ESTAGIOS, NOTIFICACOES, MATERIAIS, RAW, AVA,
)
