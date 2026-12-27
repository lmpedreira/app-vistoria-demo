"""Prepara um banco e pastas temporários e importa o backend UMA vez para todos os testes."""
import os
import sys
import tempfile

PASTA_DADOS = tempfile.mkdtemp(prefix="vn_testes_")
os.environ["DATA_DIR"] = PASTA_DADOS
os.environ.pop("RAILWAY_ENVIRONMENT", None)
os.environ.pop("AMBIENTE", None)
os.environ.pop("ASSINATURA_PROVEDOR", None)

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BACKEND = os.path.join(RAIZ, "backend")
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)
os.chdir(BACKEND)  # o app procura assets/ e frontend/ a partir daqui

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session")
def main_mod():
    import main
    return main


@pytest.fixture(scope="session")
def cliente(main_mod):
    return TestClient(main_mod.app)


def _criar_corretor(email, senha, admin=False, nome="Corretor Teste"):
    import auth
    import models
    from database import SessionLocal
    db = SessionLocal()
    try:
        existente = db.query(models.Corretor).filter(models.Corretor.email == email).first()
        if existente:
            return existente.id
        h, s = auth.gerar_hash_senha(senha)
        c = models.Corretor(nome=nome, creci="12345", telefone="", email=email,
                            senha_hash=h, senha_salt=s, administrador=1 if admin else 0, ativo=1)
        db.add(c)
        db.commit()
        return c.id
    finally:
        db.close()


@pytest.fixture(scope="session")
def contas(main_mod):
    _criar_corretor("admin@teste.com", "senha-admin-123", admin=True, nome="Administrador")
    _criar_corretor("ana@teste.com", "senha-ana-1234", nome="Ana")
    _criar_corretor("bia@teste.com", "senha-bia-1234", nome="Bia")
    return {"admin": ("admin@teste.com", "senha-admin-123"),
            "ana": ("ana@teste.com", "senha-ana-1234"),
            "bia": ("bia@teste.com", "senha-bia-1234")}


@pytest.fixture(scope="session")
def cabecalho(cliente, contas):
    """Devolve uma função: cabecalho('ana') -> {'Authorization': 'Bearer ...'}"""
    cache = {}

    def _get(quem):
        if quem not in cache:
            email, senha = contas[quem]
            r = cliente.post("/api/auth/login", json={"email": email, "senha": senha})
            assert r.status_code == 200, r.text
            cache[quem] = {"Authorization": f"Bearer {r.json()['token']}"}
        return cache[quem]
    return _get
