"""Fluxo principal da API: login, permissões, vistoria, ambiente e geração do PDF."""

DADOS_VISTORIA = {"tipo_vistoria": "Entrada", "endereco": "Rua das Flores, 100", "tipo_imovel": "Apartamento",
                  "proprietario": "Fulano de Tal", "inquilino": "Beltrano"}
AMBIENTE = {"nome": "Cozinha", "estado_conservacao": "Bom", "pintura_nova": "Sim", "observacoes": "",
            "itens": [{"tipo_item": "Pia", "estado_conservacao": "Bom", "observacoes": ""},
                      {"tipo_item": "Sifão", "estado_conservacao": "Regular", "observacoes": "vazando"}]}


def test_saude(cliente):
    assert cliente.get("/api/saude").status_code == 200


def test_login_com_senha_errada(cliente, contas):
    r = cliente.post("/api/auth/login", json={"email": contas["ana"][0], "senha": "errada-errada"})
    assert r.status_code in (400, 401)


def test_rotas_exigem_login(cliente):
    assert cliente.get("/api/vistorias").status_code == 401
    assert cliente.get("/api/auth/eu").status_code == 401
    assert cliente.get("/api/assinatura/situacao").status_code == 401


def test_quem_sou_eu(cliente, cabecalho):
    r = cliente.get("/api/auth/eu", headers=cabecalho("ana"))
    assert r.status_code == 200
    assert r.json()["email"] == "ana@teste.com"


def test_fluxo_completo_gera_pdf(cliente, cabecalho):
    h = cabecalho("ana")
    r = cliente.post("/api/vistorias", json=DADOS_VISTORIA, headers=h)
    assert r.status_code == 200, r.text
    vid = r.json()["id"]

    r = cliente.post(f"/api/vistorias/{vid}/ambientes", json=AMBIENTE, headers=h)
    assert r.status_code == 200, r.text
    assert len(r.json()["itens"]) == 2

    r = cliente.post(f"/api/vistorias/{vid}/finalizar", headers=h)
    assert r.status_code == 200, r.text

    r = cliente.get(f"/api/vistorias/{vid}/pdf", headers=h)
    assert r.status_code == 200
    assert r.content[:4] == b"%PDF"
    assert len(r.content) > 5000


def test_vistoria_concluida_nao_edita(cliente, cabecalho):
    h = cabecalho("ana")
    vid = cliente.post("/api/vistorias", json=DADOS_VISTORIA, headers=h).json()["id"]
    cliente.post(f"/api/vistorias/{vid}/ambientes", json=AMBIENTE, headers=h)
    assert cliente.post(f"/api/vistorias/{vid}/finalizar", headers=h).status_code == 200
    r = cliente.post(f"/api/vistorias/{vid}/ambientes", json=AMBIENTE, headers=h)
    assert r.status_code == 409


def test_corretor_nao_mexe_na_vistoria_de_outro(cliente, cabecalho):
    vid = cliente.post("/api/vistorias", json=DADOS_VISTORIA, headers=cabecalho("ana")).json()["id"]
    r = cliente.post(f"/api/vistorias/{vid}/ambientes", json=AMBIENTE, headers=cabecalho("bia"))
    assert r.status_code == 403


def test_listagem_pagina(cliente, cabecalho):
    r = cliente.get("/api/vistorias", headers=cabecalho("ana"))
    assert r.status_code == 200
    corpo = r.json()
    assert "itens" in corpo and "total" in corpo


def test_so_administrador_lista_corretores(cliente, cabecalho):
    assert cliente.get("/api/corretores", headers=cabecalho("ana")).status_code == 403
    r = cliente.get("/api/corretores", headers=cabecalho("admin"))
    assert r.status_code == 200
    assert len(r.json()) >= 3


def test_so_administrador_exclui_vistoria(cliente, cabecalho):
    vid = cliente.post("/api/vistorias", json=DADOS_VISTORIA, headers=cabecalho("ana")).json()["id"]
    assert cliente.delete(f"/api/vistorias/{vid}", headers=cabecalho("ana")).status_code == 403
    assert cliente.delete(f"/api/vistorias/{vid}", headers=cabecalho("admin")).status_code == 200


def test_assinatura_so_para_vistoria_existente(cliente, cabecalho):
    r = cliente.get("/api/vistorias/999999/assinatura", headers=cabecalho("ana"))
    assert r.status_code in (404, 403)


def test_arquivos_do_app_sao_servidos(cliente):
    assert cliente.get("/").status_code == 200
    assert cliente.get("/js/base.js").status_code == 200
    assert cliente.get("/sw.js").status_code == 200
