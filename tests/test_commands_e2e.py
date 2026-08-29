"""Caminho feliz de cada grupo de comando, ponta a ponta via `cli.main`,
com a rede falsificada em `auth.Client`. Cobre o que a matriz de exit codes
não cobre: os `return 0` reais de portal_cmds/doc_cmds/menu_cmds/
notas_cmds/raw_cmds/auth_cmds."""

import json

from nassaucli.infra.cookies.browser import CookieExtractionError

HOME_TEXTO = "<title>Home</title><p>Bem-vindo</p>"

HOME_DISCIPLINAS = """
<html><body>
<form>
<input type="hidden" name="__OSVSTATE" value="s1">
<input type="hidden" name="__VIEWSTATE" value="v1">
<input type="hidden" name="__VIEWSTATEGENERATOR" value="g1">
<div id="wtList_disciplinasAtual_ctl00_x">
Não informado Banco de Dados Professor(a): Fulano Sala de Aula Virtual
- - 1ª AVALIAÇÃO DATA DE INÍCIO 20/07/2026 Nota média da turma 8,00
<a class="btn-acessar-sala-virtual"
   onclick="OsAjax(arguments[0],'x_ctl00_y','x$ctl00$y','','','')">abrir</a>
</div>
</form>
</body></html>
"""

RELATORIOS_HTML = """
<html><body><form>
<input type="hidden" name="__OSVSTATE" value="s1">
<a onclick="__doPostBack('wt1','')">Histórico Acadêmico</a>
</form></body></html>
"""

MENU_HTML = """
<html><body><form>
<input type="hidden" name="__OSVSTATE" value="s1">
<a onclick="__doPostBack('wt1','')">Meus documentos</a>
</form></body></html>
"""


def test_portal_screen_home_happy_path(run_cli, logged_in):
    logged_in.kwargs["routes"] = {
        "IDP_ROUTE_LOGIN_ALUNO3.aspx": _resp(HOME_TEXTO),
    }
    r = run_cli(["home"])
    assert r.code == 0
    payload = json.loads(r.stdout)
    assert payload["screen"] == "home"
    assert payload["title"] == "Home"


def test_portal_screen_html_flag_returns_raw_html(run_cli, logged_in):
    logged_in.kwargs["routes"] = {"IDP_ROUTE_LOGIN_ALUNO3.aspx": _resp(HOME_TEXTO)}
    r = run_cli(["home", "--html"])
    assert r.code == 0
    payload = json.loads(r.stdout)
    assert payload["html"] == HOME_TEXTO


def test_notas_happy_path(run_cli, logged_in):
    logged_in.kwargs["transcript"] = [_resp(HOME_DISCIPLINAS)]
    r = run_cli(["notas"])
    assert r.code == 0
    payload = json.loads(r.stdout)
    assert payload["disciplinas"][0]["disciplina"] == "Banco de Dados"
    assert payload["disciplinas"][0]["avaliacoes"] == [{"nome": "1ª AVALIAÇÃO", "nota": None}]
    assert payload["disciplinas"][0]["media_turma"] == 8.0


def test_notas_filtra_por_disciplina(run_cli, logged_in):
    logged_in.kwargs["transcript"] = [_resp(HOME_DISCIPLINAS)]
    r = run_cli(["notas", "--disciplina", "redes"])
    assert r.code == 0
    assert json.loads(r.stdout)["disciplinas"] == []


def test_documentos_listar_happy_path(run_cli, logged_in):
    logged_in.kwargs["transcript"] = [_resp(RELATORIOS_HTML)]
    r = run_cli(["documentos", "listar"])
    assert r.code == 0
    payload = json.loads(r.stdout)
    historico = next(d for d in payload["documentos"] if d["slug"] == "historico")
    assert historico["disponivel"] is True


def test_documentos_baixar_happy_path(run_cli, logged_in, tmp_path):
    logged_in.kwargs["transcript"] = [
        _resp(RELATORIOS_HTML),
        _resp(headers={"content-type": "application/pdf"}, content=b"%PDF-1.4"),
    ]
    r = run_cli(["documentos", "baixar", "historico", "--saida", str(tmp_path)])
    assert r.code == 0
    payload = json.loads(r.stdout)
    assert payload["nome"] == "historico.pdf"


def test_menu_listar_happy_path(run_cli, logged_in):
    logged_in.kwargs["transcript"] = [_resp(MENU_HTML)]
    r = run_cli(["menu", "listar"])
    assert r.code == 0
    payload = json.loads(r.stdout)
    assert payload["itens"][0]["rotulo"] == "Meus documentos"


def test_menu_abrir_happy_path(run_cli, logged_in):
    logged_in.kwargs["transcript"] = [
        _resp(MENU_HTML),
        _resp("<title>Docs</title><p>ok</p>", url="https://x/docs"),
    ]
    r = run_cli(["menu", "abrir", "Meus documentos"])
    assert r.code == 0
    assert json.loads(r.stdout)["tipo"] == "html"


def test_raw_get_json_response(run_cli, logged_in):
    logged_in.kwargs["transcript"] = [
        _resp('{"a": 1}', headers={"content-type": "application/json"})
    ]
    r = run_cli(["raw", "get", "/x"])
    assert r.code == 0
    assert json.loads(r.stdout) == {"a": 1}


def test_raw_get_non_json_response(run_cli, logged_in):
    logged_in.kwargs["transcript"] = [_resp("<html>x</html>")]
    r = run_cli(["raw", "get", "/x"])
    assert r.code == 0
    payload = json.loads(r.stdout)
    assert payload["text"] == "<html>x</html>"


def test_raw_post_with_inline_json_data(run_cli, logged_in):
    logged_in.kwargs["transcript"] = [
        _resp('{"ok": true}', headers={"content-type": "application/json"})
    ]
    r = run_cli(["raw", "post", "/x", "--data", '{"a": 1}'])
    assert r.code == 0
    assert json.loads(r.stdout) == {"ok": True}


def test_raw_screenservice_happy_path(run_cli, logged_in):
    logged_in.kwargs["transcript"] = [
        _resp('{"status":"OK"}', headers={"content-type": "application/json"})
    ]
    r = run_cli(["raw", "screenservice", "Mod/Block/Action"])
    assert r.code == 0
    assert json.loads(r.stdout) == {"status": "OK"}


def test_accounts_use_happy_path(run_cli):
    from nassaucli.infra.storage import session_store as session

    session.save_session("alice", [])
    r = run_cli(["accounts", "use", "alice"])
    assert r.code == 0
    assert json.loads(r.stdout) == {"ok": True, "active": "alice"}


def test_logout_happy_path(run_cli):
    from nassaucli.infra.storage import session_store as session

    session.save_session("alice", [])
    r = run_cli(["logout", "--account", "alice"])
    assert r.code == 0
    assert json.loads(r.stdout) == {"ok": True, "account": "alice"}


def test_login_cookie_via_cookie_header_happy_path(run_cli, monkeypatch):
    """`auth_cmds._probe` recebe o Container (passo 5) e chama
    `container.build_client(...)` — o seam certo pra falsificar é
    `Container.build_client`, não mais `transport.Client`/`auth_cmds.Client`."""
    from nassaucli.cli.container import Container

    class _FakeProbeClient:
        def __init__(self, cookies=None, host=None):
            self._cookies = cookies or []

        def get(self, path, timeout=45):
            return _resp("ok", url="https://aluno.uninassau.edu.br/aluno/x")

        def get_cookies(self):
            return self._cookies

    monkeypatch.setattr(
        Container, "build_client", lambda self, cookies=None, host=None: _FakeProbeClient(cookies)
    )
    r = run_cli(["login-cookie", "--cookie-header", "a=b; c=d"])
    assert r.code == 0
    payload = json.loads(r.stdout)
    assert payload["ok"] is True
    assert payload["account"] == "default"


def test_login_cookie_browser_extraction_error(run_cli, monkeypatch):
    from nassaucli.commands import auth_cmds

    monkeypatch.setattr(
        auth_cmds, "extract", lambda browser: (_ for _ in ()).throw(
            CookieExtractionError("sem rookiepy")
        )
    )
    r = run_cli(["login-cookie", "--browser", "chromium"])
    assert r.code == 2


def _resp(text="", headers=None, url="https://aluno.uninassau.edu.br/x", content=None):
    from tests.conftest import FakeResponse

    return FakeResponse(text=text, headers=headers or {"content-type": "text/html"}, url=url,
                         content=content)
