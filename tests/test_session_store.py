"""Comportamentos reais (e algumas esquisitices deliberadas) de
`nassaucli.infra.storage.session_store`, isolados de `~/.config` real por
`isolated_config`."""

import json
import os
import stat

import pytest

from nassaucli.infra.storage import session_store as session


def test_config_dir_uses_xdg_config_home(isolated_config):
    from nassaucli.constants import config_dir

    assert config_dir() == str(isolated_config)


def test_config_dir_falls_back_to_home_when_xdg_empty(monkeypatch, tmp_path):
    """`os.environ.get("XDG_CONFIG_HOME") or expanduser(...)` — uma string
    VAZIA também cai no fallback (o `or`, não um `.get(..., default)`)."""
    from nassaucli.constants import config_dir

    home = tmp_path / "home2"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", "")
    assert config_dir() == os.path.join(str(home), ".config", "nassaucli")


def test_save_session_writes_0600_and_dir_0700(isolated_config):
    session.save_session("alice", [{"name": "a", "value": "b"}])
    path = session._session_path("alice")
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(os.path.dirname(path)).st_mode) == 0o700


def test_save_session_also_registers_account_and_sets_active():
    session.save_session("alice", [])
    data = session.list_accounts()
    assert data == {"active": "alice", "accounts": ["alice"]}


def test_save_session_twice_does_not_duplicate_account():
    session.save_session("alice", [])
    session.save_session("alice", [])
    data = session.list_accounts()
    assert data["accounts"] == ["alice"]


def test_session_payload_shape(monkeypatch):
    monkeypatch.setattr(session.time, "time", lambda: 1000)
    session.save_session("alice", [{"name": "a", "value": "b"}], meta={"source": "x"})
    with open(session._session_path("alice"), encoding="utf-8") as fh:
        payload = json.load(fh)
    assert payload == {
        "account": "alice",
        "saved_at": 1000,
        "cookies": [{"name": "a", "value": "b"}],
        "meta": {"source": "x"},
    }


def test_update_cookies_noop_on_missing_file():
    session.update_cookies("nunca-existiu", [{"name": "a", "value": "b"}])
    assert session.load_session("nunca-existiu") is None


def test_update_cookies_noop_on_empty_cookies():
    session.save_session("alice", [{"name": "a", "value": "b"}])
    session.update_cookies("alice", [])
    sess = session.load_session("alice")
    assert sess["cookies"] == [{"name": "a", "value": "b"}]


def test_update_cookies_noop_on_falsy_account():
    session.update_cookies("", [{"name": "a", "value": "b"}])  # não deve levantar


def test_update_cookies_adds_refreshed_at_and_preserves_meta(monkeypatch):
    monkeypatch.setattr(session.time, "time", lambda: 1000)
    session.save_session("alice", [{"name": "a", "value": "b"}], meta={"source": "x"})
    monkeypatch.setattr(session.time, "time", lambda: 2000)
    session.update_cookies("alice", [{"name": "c", "value": "d"}])
    sess = session.load_session("alice")
    assert sess["refreshed_at"] == 2000
    assert sess["meta"] == {"source": "x"}
    assert sess["cookies"] == [{"name": "c", "value": "d"}]


def test_load_session_returns_none_on_corrupt_json(isolated_config):
    from nassaucli.constants import config_dir

    os.makedirs(config_dir(), exist_ok=True)
    with open(session._session_path("alice"), "w", encoding="utf-8") as fh:
        fh.write("{")
    assert session.load_session("alice") is None


def test_load_accounts_returns_default_shape_on_corrupt_json(isolated_config):
    from nassaucli.constants import config_dir

    os.makedirs(config_dir(), exist_ok=True)
    with open(session._accounts_path(), "w", encoding="utf-8") as fh:
        fh.write("{not json")
    assert session.list_accounts() == {"active": None, "accounts": []}


# --- precedência de NASSAUCLI_COOKIE: só quando `account` é falsy ---


def test_nassaucli_cookie_applies_only_when_account_is_falsy(monkeypatch):
    monkeypatch.setenv("NASSAUCLI_COOKIE", "a=b")
    sess = session.load_session(None)
    assert sess["account"] == "env"
    assert sess["cookies"] == [
        {"name": "a", "value": "b", "domain": ".uninassau.edu.br", "path": "/"}
    ]


def test_nassaucli_cookie_ignored_with_explicit_account(monkeypatch):
    monkeypatch.setenv("NASSAUCLI_COOKIE", "a=b")
    session.save_session("alice", [{"name": "x", "value": "y"}])
    sess = session.load_session("alice")
    assert sess["account"] == "alice"
    assert sess["cookies"] == [{"name": "x", "value": "y"}]


def test_nassaucli_cookie_com_conta_explicita_sem_sessao_em_disco(monkeypatch):
    monkeypatch.setenv("NASSAUCLI_COOKIE", "a=b")
    assert session.load_session("alice") is None


def test_nassaucli_account_overrides_active_in_accounts_json(monkeypatch):
    session.save_session("alice", [])
    session.save_session("bob", [])
    session.set_active("alice")
    monkeypatch.setenv("NASSAUCLI_ACCOUNT", "bob")
    assert session.active_account() == "bob"


def test_parse_cookie_header_hardcodes_uninassau_domain():
    cookies = session.parse_cookie_header("a=b; c=d")
    assert all(c["domain"] == ".uninassau.edu.br" and c["path"] == "/" for c in cookies)


def test_parse_cookie_header_strips_leading_cookie_prefix():
    assert session.parse_cookie_header("Cookie: a=b") == session.parse_cookie_header("a=b")
    assert session.parse_cookie_header("cookie: a=b") == session.parse_cookie_header("a=b")


def test_parse_cookie_header_skips_parts_without_equals():
    cookies = session.parse_cookie_header("a=b; semigual; c=d")
    assert [c["name"] for c in cookies] == ["a", "c"]


def test_parse_cookie_header_keeps_value_with_equals():
    cookies = session.parse_cookie_header("a=b=c")
    assert cookies[0]["value"] == "b=c"


def test_session_path_sanitizes_account_name():
    """O filtro mantém letras/dígitos/`-_.` e descarta o resto — dots
    sobrevivem, mas SEM barras o resultado nunca escapa do diretório de
    config (a propriedade que realmente neutraliza o path traversal)."""
    p1 = session._session_path("../../etc/passwd")
    assert os.path.dirname(p1) == session._session_path("x").rsplit(os.sep, 1)[0]
    assert "/" not in os.path.basename(p1)
    p2 = session._session_path("///")
    assert os.path.basename(p2) == "session-default.json"


def test_delete_session_reassigns_active_to_first_remaining():
    session.save_session("alice", [])
    session.save_session("bob", [])
    session.set_active("alice")
    session.delete_session("alice")
    data = session.list_accounts()
    assert data["active"] == "bob"
    assert data["accounts"] == ["bob"]


def test_delete_session_returns_true_if_only_index_entry_existed():
    data = session._load_accounts()
    data["accounts"] = ["fantasma"]
    session._save_accounts(data)
    assert session.delete_session("fantasma") is True


def test_delete_session_returns_false_if_nothing_to_remove():
    assert session.delete_session("nunca-existiu") is False


def test_set_active_raises_keyerror_for_unknown_account():
    with pytest.raises(KeyError):
        session.set_active("desconhecida")
