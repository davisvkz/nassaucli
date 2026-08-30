"""`tests.conftest.FakeClient`: prova de que, herdando de `infra.http.client.
Client` de verdade (em vez de reimplementar `_url`/`_request` à parte), o
caminho de reautenticação (`_is_login` + replay via `sso.establish`) é
genuinely exercitável por um teste — antes da migração pra `FakeClient(
Client)`, nenhum teste alcançava esse código."""

import pytest

from nassaucli.infra.http import sso
from nassaucli.infra.http.client import AuthExpiredError
from tests.conftest import FakeClient, FakeResponse


def test_fake_client_reauths_via_sso_when_first_response_is_login_page(monkeypatch):
    login_resp = FakeResponse(text="", url="https://aluno.uninassau.edu.br/IdP/Login.aspx")
    home_resp = FakeResponse(text="Bem-vindo", url="https://aluno.uninassau.edu.br/aluno/x")

    chamou_sso = []

    def _fake_establish(session):
        chamou_sso.append(session)

    monkeypatch.setattr(sso, "establish", _fake_establish)

    client = FakeClient(
        routes={
            "https://aluno.uninassau.edu.br/aluno/x": [login_resp, home_resp],
        }
    )
    resp = client.get("/aluno/x")

    assert resp.text == "Bem-vindo"
    assert len(chamou_sso) == 1  # _establish() chamado exatamente uma vez
    assert len(client.raw_session.calls) == 2  # 1ª bateu na tela de login, 2ª já não


def test_fake_client_raises_authexpired_when_still_login_after_reauth(monkeypatch):
    login_resp = FakeResponse(text="", url="https://aluno.uninassau.edu.br/IdP/Login.aspx")

    monkeypatch.setattr(sso, "establish", lambda session: None)

    client = FakeClient(
        routes={"https://aluno.uninassau.edu.br/aluno/x": [login_resp, login_resp]},
    )
    with pytest.raises(AuthExpiredError):
        client.get("/aluno/x")
