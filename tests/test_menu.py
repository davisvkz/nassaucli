from nassaucli import menu

_HTML = """
<a onclick="OsAjax(this,'w1','wt100$wt21$wtMenu$wt9$wt107$wt28',null)">Meus documentos</a>
<a onclick="OsAjax(this,'w2','wt100$wt21$wtMenu$wt9$wt137$wt28',null)">Meus documentos</a>
<a onclick="OsAjax(this,'w3','wt100$wt21$wtMenu$wt9$wt77$wt122',null)">Meus documentos</a>
<a href="javascript:__doPostBack('wt100$wt21$wtMenu$wt9$wt77$wt557','')">
  Abrir Chamado DEPRECATED</a>
<a href="javascript:__doPostBack('wt100$wt21$wtMenu$wt9$wt101$wt6','')">Abrir Chamado</a>
"""


def test_itens_deduplica_por_rotulo_e_filtra_deprecated():
    class _Resp:
        text = _HTML

    class _FakePortal:
        def get(self, path, host=None, timeout=45):
            return _Resp()

    out = menu.itens(_FakePortal())
    rotulos = [i["rotulo"] for i in out]
    assert rotulos.count("Meus documentos") == 1
    doc = next(i for i in out if i["rotulo"] == "Meus documentos")
    assert doc["candidatos"] == 3
    assert doc["mutante"] is False

    chamado = next(i for i in out if i["rotulo"] == "Abrir Chamado")
    assert chamado["mutante"] is True
    assert chamado["candidatos"] == 1  # a variante DEPRECATED não conta
