"""Constantes compartilhadas do nassaucli."""

import os

# Hosts do Portal do Aluno UNINASSAU / Ser Educacional.
HOST_ALUNO = "aluno.uninassau.edu.br"
HOST_SEREDUC = "aluno.sereduc.com"
HOST_ADFS = "fs-educ.sempreser.com.br"

DEFAULT_HOST = HOST_ALUNO

# Host da API Ser Connect (AVA) — antes duplicado em ava.AVA_HOST,
# media/scorm._SCORM_HOST e um literal solto em disciplinas.py.
HOST_AVA = "serconnect.sereducacional.com"

# Home do portal novo — antes duplicado sob dois nomes (MEU_CURSO_PATH em
# disciplinas/serapi/screenparams, MENU_PATH em menu/notificacoes) em cinco
# módulos.
MEU_CURSO_PATH = "/Aluno/MeuCursoHome.aspx"

# Domínios cujos cookies interessam para autenticar a sessão.
COOKIE_DOMAINS = (
    "aluno.uninassau.edu.br",
    ".uninassau.edu.br",
    "uninassau.edu.br",
    "aluno.sereduc.com",
    ".sereduc.com",
    "sereduc.com",
    "fs-educ.sempreser.com.br",
    ".sempreser.com.br",
)

# Navegadores suportados -> caminho base do perfil (Linux) e nome p/ rookiepy.
BROWSERS = {
    "chromium": "chromium",
    "chrome": "chrome",
    "brave": "brave",
    "edge": "edge",
}

# User-Agent Chrome coerente com impersonate="chrome" do curl_cffi.
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def config_dir() -> str:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "nassaucli")
