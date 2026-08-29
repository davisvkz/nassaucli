from nassaucli import media


class _Resp:
    def __init__(self, headers=None, content=b""):
        self.headers = headers or {}
        self.content = content


def test_nome_do_response_filename():
    resp = _Resp(headers={"content-disposition": 'attachment; filename="Historico.pdf"'})
    assert media.nome_do_response(resp) == "Historico.pdf"


def test_nome_do_response_filename_star_rfc5987():
    resp = _Resp(headers={
        "content-disposition": "attachment; filename*=UTF-8''Declara%C3%A7%C3%A3o.pdf",
    })
    assert media.nome_do_response(resp) == "Declaração.pdf"


def test_nome_do_response_fallback_por_content_type():
    resp = _Resp(headers={"content-type": "application/pdf"})
    assert media.nome_do_response(resp, fallback="doc") == "doc.pdf"


def test_is_download_por_content_type():
    assert media.is_download(_Resp(headers={"content-type": "application/pdf"}))
    assert not media.is_download(_Resp(headers={"content-type": "text/html; charset=utf-8"}))


def test_is_download_por_magic_bytes():
    resp = _Resp(headers={}, content=b"%PDF-1.4 ...")
    assert media.is_download(resp)


def test_url_de_redirect_js():
    html = '<script>window.open("https://x.example/a.pdf");</script>'
    assert media.url_de_redirect_js(html) == "https://x.example/a.pdf"
    assert media.url_de_redirect_js("<html>nada</html>") is None
