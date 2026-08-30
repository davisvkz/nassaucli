"""`ava_download._dl_page`: extração do link no corpo de uma "webaula".

Sem cobertura antes da migração pro DOM (selectolax) — escrito junto com a
conversão de `_PAGE_LINK_RE` (regex) para `dom.um(...,"[href]")`."""

from nassaucli import ava_download


class _FakeAvaPagina:
    def __init__(self, body):
        self._body = body

    def page(self, uuid):
        return {"name": "Aula gravada", "body": self._body}


def test_dl_page_link_externo_relata_url_para_baixar_manualmente():
    ava = _FakeAvaPagina('<p>Assista em <a href="https://exemplo.com/x">aqui</a></p>')
    out = ava_download._dl_page(ava, "u1", "Webaula 1", "/tmp/x", "max")
    assert out["tipo"] == "webaula"
    assert out["status"] == "link externo, baixe manualmente: https://exemplo.com/x"


def test_dl_page_sem_link_no_corpo():
    ava = _FakeAvaPagina("<p>Sem gravação, só o convite da reunião.</p>")
    out = ava_download._dl_page(ava, "u1", "Webaula 1", "/tmp/x", "max")
    assert out == {"tipo": "webaula", "name": "Webaula 1", "status": "sem link no corpo da página"}


def test_dl_page_corpo_ausente_conta_como_sem_link():
    ava = _FakeAvaPagina(None)
    out = ava_download._dl_page(ava, "u1", None, "/tmp/x", "max")
    assert out["status"] == "sem link no corpo da página"
