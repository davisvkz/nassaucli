"""nassau — CLI do Portal do Aluno UNINASSAU.

Saída JSON por padrão (pipeável a `jq`); use --table para leitura humana.
Autenticação por reuso dos cookies do navegador (`login-cookie`).
"""

import argparse
import sys

from nassaucli import __version__, endpoints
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
from nassaucli.output import error


def _add_common(p):
    p.add_argument("--account", help="Conta a usar (padrão: ativa).")
    p.add_argument("--table", action="store_true", help="Saída em tabela em vez de JSON.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nassau",
        description="CLI do Portal do Aluno UNINASSAU (reusa cookies do navegador).",
    )
    parser.add_argument("--version", action="version", version=f"nassau {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    # --- auth ---
    p = sub.add_parser("login-cookie", help="Importa a sessão logada do navegador.")
    p.add_argument("--browser", default="chromium",
                   choices=["chromium", "chrome", "brave", "edge"],
                   help="Navegador de origem dos cookies (padrão: chromium).")
    p.add_argument("--cookie-header", nargs="?", const="-", default=None,
                   help="Alternativa: cole o header Cookie do DevTools ('-' lê do stdin).")
    p.add_argument("--account-name", default="default",
                   help="Nome da conta a salvar (padrão: default).")
    _add_common(p)
    p.set_defaults(func=auth_cmds.cmd_login_cookie)

    p = sub.add_parser("whoami", help="Mostra a sessão ativa e valida a autenticação.")
    _add_common(p)
    p.set_defaults(func=auth_cmds.cmd_whoami)

    p = sub.add_parser("logout", help="Remove a sessão salva de uma conta.")
    _add_common(p)
    p.set_defaults(func=auth_cmds.cmd_logout)

    p = sub.add_parser("accounts", help="Lista contas ou troca a ativa.")
    asub = p.add_subparsers(dest="accounts_action")
    alist = asub.add_parser("list", help="Lista contas salvas.")
    _add_common(alist)
    ause = asub.add_parser("use", help="Define a conta ativa.")
    ause.add_argument("name")
    _add_common(ause)
    _add_common(p)
    p.set_defaults(func=auth_cmds.cmd_accounts, accounts_action="list")

    # --- áreas do portal (dirigidas pelo mapa em endpoints.SCREENS) ---
    # Specs sem "group" viram comando na raiz; specs com "group" entram sob um
    # subparser criado sob demanda (hoje só "legado", o portal antigo).
    _grupos_sub = {}

    def _alvo_screen(grupo):
        if not grupo:
            return sub
        if grupo not in _grupos_sub:
            gp = sub.add_parser(grupo, help=endpoints.GRUPOS.get(grupo, grupo))
            _grupos_sub[grupo] = gp.add_subparsers(dest=f"{grupo}_action", required=True)
        return _grupos_sub[grupo]

    for name, spec in endpoints.SCREENS.items():
        cmd = spec.get("cmd", name)
        p = _alvo_screen(spec.get("group")).add_parser(cmd, help=spec.get("help", cmd))
        p.add_argument("--html", action="store_true", help="Retorna o HTML cru do screen.")
        p.add_argument("--text", action="store_true", help="Força extração de texto visível.")
        for flag in spec.get("args", ()):
            p.add_argument(f"--{flag}", help=f"Sobrescreve {flag} (padrão: descoberto na home).")
        _add_common(p)
        p.set_defaults(func=portal_cmds.make(name))

    # --- notas (extraídas dos cards de disciplina da home; sem tela dedicada) ---
    p = sub.add_parser("notas", help="Notas por disciplina (avaliações e média da turma).")
    p.add_argument("--disciplina", help="Filtra por nome (ou trecho), tolerante a acento/caixa.")
    p.add_argument("--paginas", type=int, default=8,
                   help="Máximo de páginas da lista de disciplinas (padrão: 8).")
    p.add_argument("--pausa", type=float, default=0.8,
                   help="Segundos entre requests ao portal (padrão: 0.8).")
    _add_common(p)
    p.set_defaults(func=notas_cmds.cmd_notas)

    # --- documentos (declarações e histórico, de /portalaluno/Relatorios.aspx) ---
    pd = sub.add_parser("documentos", help="Declarações e histórico acadêmico (em PDF).")
    dsub = pd.add_subparsers(dest="documentos_action", required=True)

    dl = dsub.add_parser("listar", help="Lista os documentos disponíveis agora.")
    _add_common(dl); dl.set_defaults(func=doc_cmds.cmd_listar)

    db = dsub.add_parser("baixar", help="Baixa um documento (ou --tudo).")
    db.add_argument("chave", nargs="?", help="Slug do catálogo ou o texto do link.")
    db.add_argument("--tudo", action="store_true", help="Baixa todos os documentos do catálogo.")
    db.add_argument("--saida", default="./documentos",
                    help="Pasta de saída (padrão: ./documentos).")
    db.add_argument("--pausa", type=float, default=0.8,
                    help="Segundos entre downloads com --tudo (padrão: 0.8).")
    _add_common(db); db.set_defaults(func=doc_cmds.cmd_baixar)

    # --- menu (itens do portal só acessíveis por postback) ---
    pm = sub.add_parser("menu", help="Itens do menu do portal (documentos, chamados, etc).")
    msub = pm.add_subparsers(dest="menu_action", required=True)

    ml = msub.add_parser("listar", help="Lista os itens do menu disponíveis agora.")
    _add_common(ml); ml.set_defaults(func=menu_cmds.cmd_listar)

    ma = msub.add_parser(
        "abrir", help="Abre um item do menu pelo rótulo (ex.: \"Meus documentos\")."
    )
    ma.add_argument("rotulo", help="Rótulo do item, como aparece em `nassau menu listar`.")
    ma.add_argument("--saida", default="./menu", help="Pasta de saída se vier um arquivo.")
    ma.add_argument("--confirmar", action="store_true",
                    help="Exigido para itens que mudam algo de verdade no portal.")
    _add_common(ma); ma.set_defaults(func=menu_cmds.cmd_abrir)

    # --- raw ---
    p = sub.add_parser("raw", help="Acesso bruto a qualquer endpoint.")
    rsub = p.add_subparsers(dest="raw_action", required=True)

    rg = rsub.add_parser("get", help="GET em um path.")
    rg.add_argument("path")
    rg.add_argument("--host", default=DEFAULT_HOST,
                    help=f"Host (padrão: {DEFAULT_HOST}; ex.: {HOST_SEREDUC}).")
    _add_common(rg)
    rg.set_defaults(func=raw_cmds.cmd_raw_get)

    rp = rsub.add_parser("post", help="POST JSON em um path.")
    rp.add_argument("path")
    rp.add_argument("--host", default=DEFAULT_HOST, help=f"Host (padrão: {DEFAULT_HOST}).")
    rp.add_argument("--data", help="Corpo JSON: string, @arquivo.json, ou '-' (stdin).")
    _add_common(rp)
    rp.set_defaults(func=raw_cmds.cmd_raw_post)

    rs = rsub.add_parser("screenservice", help="Chama um screenservice OutSystems.")
    rs.add_argument("ref", help="<Module>/<Block>/<Action>")
    rs.add_argument("--host", default=HOST_SEREDUC, help=f"Host (padrão: {HOST_SEREDUC}).")
    rs.add_argument("--input", help="inputParameters JSON: string, @arquivo, ou '-'.")
    rs.add_argument("--view", help="viewName (ex.: MainFlow.Tela).")
    rs.add_argument("--module-version", help="versionInfo.moduleVersion.")
    rs.add_argument("--api-version", help="versionInfo.apiVersion.")
    rs.add_argument("--csrf", help="X-CSRFToken, se exigido.")
    _add_common(rs)
    rs.set_defaults(func=raw_cmds.cmd_raw_screenservice)

    # --- ava (sala de aula virtual — Ser Connect) ---
    pa = sub.add_parser("ava", help="Sala de aula virtual (AVA / Ser Connect).")
    asub = pa.add_subparsers(dest="ava_action", required=True)

    a = asub.add_parser("login", help="Autentica no AVA e mostra a disciplina atual.")
    _add_common(a); a.set_defaults(func=ava_cmds.cmd_login)

    a = asub.add_parser("disciplina", help="Disciplina atual (árvore de conteúdo).")
    a.add_argument("--light", action="store_true", help="Versão enxuta (sem a árvore).")
    _add_common(a); a.set_defaults(func=ava_cmds.cmd_disciplina)

    a = asub.add_parser("unidades", help="Lista as unidades da disciplina atual.")
    _add_common(a); a.set_defaults(func=ava_cmds.cmd_unidades)

    a = asub.add_parser("conteudo", help="Lista conteúdos (vídeos/arquivos); --unidade p/ detalhe.")
    a.add_argument("--unidade", help="UUID da unidade para listar vídeos/SCORM.")
    _add_common(a); a.set_defaults(func=ava_cmds.cmd_conteudo)

    a = asub.add_parser("progresso", help="Progresso na disciplina.")
    _add_common(a); a.set_defaults(func=ava_cmds.cmd_progresso)

    a = asub.add_parser("professores", help="Professores/mediadores da disciplina.")
    _add_common(a); a.set_defaults(func=ava_cmds.cmd_professores)

    a = asub.add_parser("calendario", help="Resumo do calendário.")
    a.add_argument("--data", help="start_date (YYYY-MM-DD).")
    _add_common(a); a.set_defaults(func=ava_cmds.cmd_calendario)

    a = asub.add_parser("tutoriais", help="Tutoriais.")
    _add_common(a); a.set_defaults(func=ava_cmds.cmd_tutoriais)

    a = asub.add_parser("weblinks", help="Weblinks da disciplina.")
    _add_common(a); a.set_defaults(func=ava_cmds.cmd_weblinks)

    a = asub.add_parser("raw", help="GET cru em um path da API de conteúdo do AVA.")
    a.add_argument("path", help="ex.: /discipline  ou  /units/<uuid>")
    _add_common(a); a.set_defaults(func=ava_cmds.cmd_raw)

    a = asub.add_parser("disciplinas",
                        help="Lista as disciplinas matriculadas no semestre (via portal).")
    a.add_argument("--paginas", type=int, default=8,
                   help="Máximo de páginas da lista a percorrer (padrão: 8).")
    a.add_argument("--pausa", type=float, default=0.8,
                   help="Segundos entre requests ao portal (padrão: 0.8).")
    _add_common(a); a.set_defaults(func=ava_cmds.cmd_disciplinas)

    a = asub.add_parser("trocar", help="Troca a disciplina atual do AVA pelo nome.")
    a.add_argument("nome", help="Nome (ou trecho) da disciplina, como aparece no portal.")
    a.add_argument("--pausa", type=float, default=0.8, help="Segundos entre requests.")
    _add_common(a); a.set_defaults(func=ava_cmds.cmd_trocar)

    a = asub.add_parser("baixar", help="Baixa vídeos (MP4) e arquivos (PDF/ebook) para uma pasta.")
    a.add_argument("--unidade", help="UUID da unidade a baixar.")
    a.add_argument("--tudo", action="store_true", help="Baixa todas as unidades da disciplina.")
    a.add_argument("--todas-disciplinas", action="store_true",
                   help="Baixa TODAS as disciplinas matriculadas (troca a atual no portal).")
    a.add_argument("--disciplina", action="append", metavar="NOME",
                   help="Com --todas-disciplinas: só as que casam com NOME (repetível).")
    a.add_argument("--paginas", type=int, default=8,
                   help="Máximo de páginas da lista de disciplinas (padrão: 8).")
    a.add_argument("--pausa", type=float, default=0.8,
                   help="Segundos entre trocas de disciplina (padrão: 0.8).")
    a.add_argument("--tipo", choices=["video", "arquivo", "scorm", "todos"], default="todos",
                   help="O que baixar (padrão: todos).")
    a.add_argument("--saida", default="./aulas", help="Pasta de saída (padrão: ./aulas).")
    a.add_argument("--quality", default="max", help="Resolução do vídeo: max|1080p|720p|480p.")
    _add_common(a); a.set_defaults(func=ava_cmds.cmd_baixar)

    return parser


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    parser = build_parser()
    args = parser.parse_args(argv)
    # defaults p/ atributos comuns que podem faltar em subparsers aninhados
    for attr in ("account", "table"):
        if not hasattr(args, attr):
            setattr(args, attr, None)
    try:
        return args.func(args)
    except BrokenPipeError:
        return 0
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # rede/parse inesperados
        return error(f"{type(exc).__name__}: {exc}", 1)


if __name__ == "__main__":
    raise SystemExit(main())
