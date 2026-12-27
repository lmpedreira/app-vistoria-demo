"""Servidor de arquivos do front + navegador de celular (390x844) com a API simulada."""
import functools
import http.server
import os
import threading

import pytest

pw = pytest.importorskip("playwright.sync_api", reason="Playwright não instalado (pip install playwright && playwright install chromium)")

FRONTEND = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend"))
CORRETOR = {"id": 1, "nome": "Maria Corretora", "creci": "123", "email": "m@x.com", "administrador": False}


class _Silencioso(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope="session")
def url_base():
    handler = functools.partial(_Silencioso, directory=FRONTEND)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/"
    srv.shutdown()


@pytest.fixture(scope="session")
def navegador():
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:  # navegador não instalado
            pytest.skip(f"Chromium indisponível: {e}")
        yield b
        b.close()


def _rota_api(r):
    u, m = r.request.url, r.request.method
    if "/api/auth/eu" in u:
        return r.fulfill(json=CORRETOR)
    if m == "POST" and u.endswith("/api/vistorias"):
        return r.fulfill(json={"id": 1, "status": "Em andamento"})
    if "/api/vistorias/resumo" in u:
        return r.fulfill(json={"em_andamento": 0, "concluidas": 0, "rascunhos": 0, "recentes": []})
    if "/api/vistorias" in u and m == "GET":
        return r.fulfill(json={"itens": [], "total": 0, "pagina": 1, "paginas": 1})
    return r.fulfill(json={})


@pytest.fixture()
def pagina(navegador, url_base):
    ctx = navegador.new_context(viewport={"width": 390, "height": 844}, service_workers="allow")
    pg = ctx.new_page()
    pg.erros = []
    pg.dialogos_nativos = []
    pg.on("pageerror", lambda e: pg.erros.append(str(e)))
    pg.on("dialog", lambda d: (pg.dialogos_nativos.append(d.message), d.dismiss()))
    pg.route("**/api/**", _rota_api)
    pg.route("**/fonts.g*/**", lambda r: r.abort())
    pg.add_init_script("sessionStorage.setItem('vn_token','x');sessionStorage.setItem('vn_splash','1')")
    pg.goto(url_base)
    pg.wait_for_timeout(1000)
    pg.ctx = ctx
    yield pg
    ctx.close()


def abrir_passo2(pg):
    pg.evaluate("selecionarVistoria('entrada')")
    pg.wait_for_timeout(400)
    pg.fill("#imovel-endereco", "Rua A, 10")
    pg.click("#btn-step1-next")
    pg.wait_for_timeout(900)
