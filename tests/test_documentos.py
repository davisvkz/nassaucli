from nassaucli import documentos


class _Resp:
    def __init__(self, text):
        self.text = text


class _FakePortal:
    """Só o suficiente para `documentos.listar` (chama portal.get)."""

    def __init__(self, html):
        self._html = html

    def get(self, path, host=None, timeout=45):
        return _Resp(self._html)


def test_listar_cobre_todo_o_catalogo(relatorios_html):
    portal = _FakePortal(relatorios_html)
    itens = documentos.listar(portal)
    slugs = {i["slug"] for i in itens}
    assert slugs == set(documentos.CATALOGO)
    assert all(i["disponivel"] for i in itens)


def test_listar_reporta_drift_quando_rotulo_some():
    html_sem_historico = "<html><body>nada aqui</body></html>"
    portal = _FakePortal(html_sem_historico)
    itens = documentos.listar(portal)
    hist = next(i for i in itens if i["slug"] == "historico")
    assert hist["disponivel"] is False
