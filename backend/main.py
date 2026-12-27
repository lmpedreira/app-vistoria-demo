"""
main.py
API principal do app de Vistoria Imobiliária - Imobiliária Exemplo.

SEGURANÇA: a partir desta versão, TODAS as rotas (exceto /api/auth/login e os
arquivos estáticos do próprio app) exigem um token de login válido, enviado
no cabeçalho "Authorization: Bearer <token>". Fotos e documentos não ficam
mais numa pasta pública: só são entregues por uma rota protegida, uma de
cada vez, para quem estiver logado.

Endpoints principais:
- POST /api/auth/login                      -> login do corretor, devolve um token
- POST /api/vistorias                       -> cria uma nova vistoria (corretor vem do token)
- GET  /api/vistorias                       -> lista vistorias, paginada
- POST /api/vistorias/{id}/ambientes        -> adiciona um ambiente à vistoria
- POST /api/ambientes/{id}/fotos            -> envia foto para um ambiente (com validação)
- GET  /api/fotos/{id}/arquivo              -> baixa uma foto (só autenticado)
- GET  /api/documentos/{id}/arquivo         -> baixa um documento (só autenticado)
- POST /api/vistorias/{id}/finalizar        -> gera o PDF e marca a vistoria como "Concluída"
- PUT  /api/vistorias/{id}                 -> atualiza dados do imóvel (em andamento)
- GET  /api/vistorias/resumo               -> contadores da tela inicial
- GET  /api/vistorias/{id}/pdf              -> baixa o PDF gerado
- DELETE /api/vistorias/{id}              -> exclui (somente administrador; concluída exige {"senha": "..."})
"""
import logging
import os
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Query, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text, func, or_
from sqlalchemy.orm import Session, joinedload
from typing import Optional

from deps import autentique, obter_corretor_logado
from routers import assinatura as assinatura_router
from routers.assinatura import _pedido_ativo
import config
import models
import schemas
import auth
from database import engine, get_db, Base, garantir_colunas, SessionLocal
from pdf_generator import gerar_pdf_vistoria

# Cria as tabelas do banco (se ainda não existirem)
Base.metadata.create_all(bind=engine)
garantir_colunas()

BASE_DIR = os.path.dirname(__file__)
UPLOAD_DIR = config.UPLOAD_DIR  # pasta persistente (DATA_DIR) quando definida
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = FastAPI(title="Imobiliária Exemplo - Vistoria")

# CORS: o app é servido pelo próprio backend (mesma origem), então NÃO precisa
# de CORS. Só habilite se for necessário, listando domínios na variável de
# ambiente CORS_ORIGINS (separados por vírgula). Nunca use "*" em produção.
_origens_cors = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]
if _origens_cors:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_origens_cors,
        allow_methods=["*"],
        allow_headers=["*"],
    )

FRONTEND_DIR = os.path.join(BASE_DIR, "..", "frontend")


# ---------------------- AUTENTICAÇÃO ----------------------

# Proteção contra tentativa de adivinhar senha: após MAX_FALHAS_LOGIN erros
# seguidos vindos do mesmo IP, bloqueia novas tentativas por alguns minutos.
# (Fica em memória: reiniciar o servidor zera a contagem — suficiente aqui.)
MAX_FALHAS_LOGIN = 5
BLOQUEIO_LOGIN_SEGUNDOS = 600
_falhas_login: dict = {}


def _ip_cliente(request: Request) -> str:
    return request.client.host if request.client else "desconhecido"


@app.post("/api/auth/login", response_model=schemas.LoginOut)
def login(dados: schemas.LoginIn, request: Request, db: Session = Depends(get_db)):
    ip = _ip_cliente(request)
    agora = time.time()
    falhas, desde = _falhas_login.get(ip, (0, agora))
    if falhas >= MAX_FALHAS_LOGIN:
        if agora - desde < BLOQUEIO_LOGIN_SEGUNDOS:
            raise HTTPException(status_code=429, detail="Muitas tentativas. Aguarde alguns minutos e tente novamente.")
        falhas, desde = 0, agora

    corretor = db.query(models.Corretor).filter(models.Corretor.email == dados.email.lower()).first()

    # Mensagem genérica de propósito: não dizer se foi o e-mail ou a senha que
    # errou, pra não ajudar alguém tentando adivinhar e-mails cadastrados.
    credenciais_invalidas = HTTPException(status_code=401, detail="E-mail ou senha incorretos.")

    if not corretor or not corretor.ativo or not auth.verificar_senha(dados.senha, corretor.senha_hash, corretor.senha_salt):
        _falhas_login[ip] = (falhas + 1, desde if falhas else agora)
        raise credenciais_invalidas

    _falhas_login.pop(ip, None)
    token = auth.criar_token(corretor.id)
    return {"token": token, "corretor": corretor}


@app.get("/api/auth/eu", response_model=schemas.CorretorOut)
def quem_sou_eu(corretor_atual: models.Corretor = Depends(obter_corretor_logado)):
    """Usado pelo frontend para validar se o token salvo ainda é válido ao abrir o app."""
    return corretor_atual


# ---------------------- REGRAS DE EDIÇÃO ----------------------
# Só quem criou a vistoria (ou o administrador) pode alterá-la, e só enquanto
# estiver "Em andamento": depois de concluída, o laudo é o registro de garantia.

def _checar_vistoria_editavel(vistoria, corretor):
    if not vistoria:
        raise HTTPException(status_code=404, detail="Vistoria não encontrada")
    if vistoria.corretor_id != corretor.id and not corretor.administrador:
        raise HTTPException(status_code=403, detail="Esta vistoria pertence a outro corretor.")
    if vistoria.status == "Concluída":
        raise HTTPException(status_code=409, detail="Vistoria já concluída: não pode mais ser alterada.")
    return vistoria


def _vistoria_editavel(db, vistoria_id, corretor):
    vistoria = db.query(models.Vistoria).filter(models.Vistoria.id == vistoria_id).first()
    return _checar_vistoria_editavel(vistoria, corretor)


def _ambiente_editavel(db, ambiente_id, corretor):
    ambiente = db.query(models.Ambiente).filter(models.Ambiente.id == ambiente_id).first()
    if not ambiente:
        raise HTTPException(status_code=404, detail="Ambiente não encontrado")
    _checar_vistoria_editavel(ambiente.vistoria, corretor)
    return ambiente


# ---------------------- SAÚDE (usada pela hospedagem) ----------------------

@app.get("/api/saude")
def saude(db: Session = Depends(get_db)):
    """Sem login: a hospedagem usa para saber se o app está de pé. Não expõe dados."""
    db.execute(text("SELECT 1"))
    return {"status": "ok", "versao": "2026-12-12-corrigir-email", "armazenamento_persistente": config.ARMAZENAMENTO_PERSISTENTE}


# ---------------------- ADMINISTRAÇÃO DE CORRETORES (somente administrador) ----------------------
# Na hospedagem não há terminal à mão, então o administrador cadastra os
# corretores pelo próprio app. (criar_corretor.py continua valendo no computador.)

def exigir_administrador(corretor_atual: models.Corretor = Depends(obter_corretor_logado)) -> models.Corretor:
    if not corretor_atual.administrador:
        raise HTTPException(status_code=403, detail="Somente o administrador pode fazer isso.")
    return corretor_atual


def _validar_novo_login(email: str, senha: str):
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email or ""):
        raise HTTPException(status_code=400, detail="E-mail inválido.")
    if len(senha or "") < 8:
        raise HTTPException(status_code=400, detail="A senha precisa ter pelo menos 8 caracteres.")


@app.get("/api/corretores", response_model=list[schemas.CorretorAdminOut])
def listar_corretores(db: Session = Depends(get_db), admin: models.Corretor = Depends(exigir_administrador)):
    return db.query(models.Corretor).order_by(models.Corretor.nome).all()


@app.post("/api/corretores", response_model=schemas.CorretorAdminOut)
def cadastrar_corretor(
    dados: schemas.CorretorCriarIn,
    db: Session = Depends(get_db),
    admin: models.Corretor = Depends(exigir_administrador),
):
    email = dados.email.strip().lower()
    _validar_novo_login(email, dados.senha)
    if not dados.nome.strip() or not dados.creci.strip():
        raise HTTPException(status_code=400, detail="Informe nome e CRECI.")
    if db.query(models.Corretor).filter(models.Corretor.email == email).first():
        raise HTTPException(status_code=409, detail="Já existe um corretor com esse e-mail.")
    senha_hash, senha_salt = auth.gerar_hash_senha(dados.senha)
    novo = models.Corretor(
        nome=dados.nome.strip(), creci=dados.creci.strip(), telefone=(dados.telefone or "").strip(),
        email=email, senha_hash=senha_hash, senha_salt=senha_salt,
        administrador=1 if dados.administrador else 0, ativo=1,
    )
    db.add(novo)
    db.commit()
    db.refresh(novo)
    return novo


@app.post("/api/corretores/{corretor_id}/ativo", response_model=schemas.CorretorAdminOut)
def definir_corretor_ativo(
    corretor_id: int,
    ativo: bool,
    db: Session = Depends(get_db),
    admin: models.Corretor = Depends(exigir_administrador),
):
    alvo = db.query(models.Corretor).filter(models.Corretor.id == corretor_id).first()
    if not alvo:
        raise HTTPException(status_code=404, detail="Corretor não encontrado.")
    if alvo.id == admin.id and not ativo:
        raise HTTPException(status_code=400, detail="Você não pode desativar o seu próprio acesso.")
    alvo.ativo = 1 if ativo else 0
    db.commit()
    db.refresh(alvo)
    return alvo


@app.post("/api/corretores/{corretor_id}/senha")
def redefinir_senha_corretor(
    corretor_id: int,
    dados: schemas.NovaSenhaIn,
    db: Session = Depends(get_db),
    admin: models.Corretor = Depends(exigir_administrador),
):
    alvo = db.query(models.Corretor).filter(models.Corretor.id == corretor_id).first()
    if not alvo:
        raise HTTPException(status_code=404, detail="Corretor não encontrado.")
    if len(dados.senha or "") < 8:
        raise HTTPException(status_code=400, detail="A senha precisa ter pelo menos 8 caracteres.")
    alvo.senha_hash, alvo.senha_salt = auth.gerar_hash_senha(dados.senha)
    db.commit()
    return {"mensagem": "Senha redefinida."}


def criar_administrador_inicial():
    """
    Primeiro acesso na hospedagem: se as variáveis ADMIN_EMAIL e ADMIN_SENHA
    estiverem definidas e esse e-mail ainda não existir, cria o administrador.
    (Depois de entrar, apague ADMIN_SENHA das variáveis do serviço.)
    """
    email = (os.environ.get("ADMIN_EMAIL") or "").strip().lower()
    senha = os.environ.get("ADMIN_SENHA") or ""
    if not email or not senha:
        return
    db = SessionLocal()
    try:
        if db.query(models.Corretor).filter(models.Corretor.email == email).first():
            return
        if len(senha) < 8:
            print("[ADMIN] ADMIN_SENHA precisa ter pelo menos 8 caracteres; administrador não criado.")
            return
        senha_hash, senha_salt = auth.gerar_hash_senha(senha)
        db.add(models.Corretor(
            nome=os.environ.get("ADMIN_NOME") or "Administrador",
            creci=os.environ.get("ADMIN_CRECI") or "-",
            telefone="", email=email, senha_hash=senha_hash, senha_salt=senha_salt,
            administrador=1, ativo=1,
        ))
        db.commit()
        print(f"[ADMIN] Administrador {email} criado. Remova ADMIN_SENHA das variáveis do serviço.")
    finally:
        db.close()


criar_administrador_inicial()


# ---------------------- VALIDAÇÃO DE UPLOAD ----------------------

TIPOS_IMAGEM_PERMITIDOS = {"image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"}
TAMANHO_MAXIMO_IMAGEM = 15 * 1024 * 1024  # 15 MB
TIPOS_DOCUMENTO_PERMITIDOS = TIPOS_IMAGEM_PERMITIDOS | {"application/pdf"}
TAMANHO_MAXIMO_DOCUMENTO = 20 * 1024 * 1024  # 20 MB


def salvar_upload_validado(arquivo: UploadFile, pasta_destino: str, tipos_permitidos: set, tamanho_maximo: int) -> str:
    """
    Valida o tipo (content-type) e o tamanho do arquivo enviado antes de
    gravar no disco, com um nome aleatório (não o nome original do arquivo,
    pra evitar path traversal ou nomes maliciosos). Lança HTTPException 400
    se o arquivo não passar na validação.
    """
    if arquivo.content_type not in tipos_permitidos:
        raise HTTPException(
            status_code=400,
            detail=f"Tipo de arquivo não permitido ({arquivo.content_type}). Envie uma imagem (ou PDF, quando for documento).",
        )

    tamanho_total = 0
    extensao = os.path.splitext(arquivo.filename or "")[1][:10]
    nome_unico = f"{uuid.uuid4().hex}{extensao}"
    caminho_destino = os.path.join(pasta_destino, nome_unico)

    with open(caminho_destino, "wb") as buffer:
        while True:
            bloco = arquivo.file.read(1024 * 1024)
            if not bloco:
                break
            tamanho_total += len(bloco)
            if tamanho_total > tamanho_maximo:
                buffer.close()
                os.remove(caminho_destino)
                raise HTTPException(
                    status_code=400,
                    detail=f"Arquivo maior que o limite permitido ({tamanho_maximo // (1024*1024)} MB).",
                )
            buffer.write(bloco)

    return caminho_destino


# ---------------------- VISTORIA ----------------------

@app.post("/api/vistorias", response_model=schemas.VistoriaOut)
def criar_vistoria(
    dados: schemas.VistoriaCreate,
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    if dados.tipo_vistoria == "Saída" and dados.vistoria_entrada_id:
        entrada = db.query(models.Vistoria).filter(models.Vistoria.id == dados.vistoria_entrada_id).first()
        if not entrada:
            raise HTTPException(status_code=404, detail="Vistoria de entrada informada não foi encontrada.")
        if entrada.tipo_vistoria != "Entrada":
            raise HTTPException(status_code=400, detail="A vistoria vinculada precisa ser do tipo Entrada.")

    vistoria = models.Vistoria(corretor_id=corretor_atual.id, status="Em andamento", **dados.model_dump())
    db.add(vistoria)
    db.commit()
    db.refresh(vistoria)
    return vistoria


@app.put("/api/vistorias/{vistoria_id}", response_model=schemas.VistoriaOut)
def atualizar_vistoria(
    vistoria_id: int,
    dados: schemas.VistoriaCreate,
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    """Atualiza os dados do imóvel (passo 1) de uma vistoria em andamento, ao voltar ou retomar."""
    vistoria = _vistoria_editavel(db, vistoria_id, corretor_atual)
    for campo, valor in dados.model_dump().items():
        setattr(vistoria, campo, valor)
    db.commit()
    db.refresh(vistoria)
    return vistoria


@app.get("/api/vistorias/entradas-disponiveis", response_model=list[schemas.VistoriaResumoOut])
def listar_entradas_disponiveis(
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    """Lista vistorias de Entrada concluídas, para vincular a uma vistoria de Saída."""
    return (
        db.query(models.Vistoria)
        .options(joinedload(models.Vistoria.corretor))
        .filter(models.Vistoria.tipo_vistoria == "Entrada", models.Vistoria.status == "Concluída")
        .order_by(models.Vistoria.id.desc())
        .all()
    )


@app.get("/api/vistorias", response_model=schemas.PaginaVistoriasOut)
def listar_vistorias(
    pagina: int = Query(1, ge=1),
    por_pagina: int = Query(20, ge=1, le=100),
    status: Optional[str] = Query(None),
    meus: bool = Query(False),
    busca: Optional[str] = Query(None, max_length=80),
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    consulta = db.query(models.Vistoria).options(
        joinedload(models.Vistoria.corretor), joinedload(models.Vistoria.pedidos_assinatura)
    )
    assinada = or_(
        models.Vistoria.concluida_fora_app_em.isnot(None),
        models.Vistoria.pedidos_assinatura.any(models.PedidoAssinatura.status == "Concluído"),
    )
    if status == "Em andamento":
        consulta = consulta.filter(models.Vistoria.status == "Em andamento")
    elif status == "Aguardando assinatura":
        consulta = consulta.filter(models.Vistoria.status == "Concluída", ~assinada)
    elif status == "Concluída":
        consulta = consulta.filter(models.Vistoria.status == "Concluída", assinada)
    termo = (busca or "").strip().lstrip("#")
    if termo:
        padrao = f"%{termo}%"
        condicoes = [
            models.Vistoria.endereco.ilike(padrao),
            models.Vistoria.numero_contrato.ilike(padrao),
            models.Vistoria.proprietario.ilike(padrao),
            models.Vistoria.inquilino.ilike(padrao),
        ]
        if termo.isdigit():
            condicoes.append(models.Vistoria.id == int(termo))
        consulta = consulta.filter(or_(*condicoes))
    if meus:
        consulta = consulta.filter(models.Vistoria.corretor_id == corretor_atual.id)
    total = consulta.count()
    total_paginas = max(1, (total + por_pagina - 1) // por_pagina)

    itens = (
        consulta.order_by(models.Vistoria.id.desc())
        .offset((pagina - 1) * por_pagina)
        .limit(por_pagina)
        .all()
    )

    return {
        "itens": itens,
        "total": total,
        "pagina": pagina,
        "por_pagina": por_pagina,
        "total_paginas": total_paginas,
    }


@app.get("/api/vistorias/resumo")
def resumo_vistorias(
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    """
    Contadores da tela inicial, do corretor logado:
    - hoje / mes: vistorias CONCLUÍDAS (laudo finalizado) hoje e no mês, no horário de Brasília;
    - rascunho: vistorias ainda em andamento.
    """
    try:
        fuso = ZoneInfo("America/Sao_Paulo")
    except Exception:
        # Servidor sem banco de fusos horários: o Brasil não tem horário de verão desde 2019,
        # então um deslocamento fixo de -3 h dá o mesmo resultado.
        fuso = timezone(timedelta(hours=-3))
    agora = datetime.now(fuso)
    inicio_dia = agora.replace(hour=0, minute=0, second=0, microsecond=0)
    inicio_mes = inicio_dia.replace(day=1)
    para_utc = lambda d: d.astimezone(timezone.utc).replace(tzinfo=None)  # banco guarda UTC sem fuso

    base = db.query(models.Vistoria).filter(models.Vistoria.corretor_id == corretor_atual.id)
    concluidas = base.filter(models.Vistoria.status == "Concluída")
    quando = func.coalesce(models.Vistoria.concluida_em, models.Vistoria.criado_em)
    return {
        "hoje": concluidas.filter(quando >= para_utc(inicio_dia)).count(),
        "mes": concluidas.filter(quando >= para_utc(inicio_mes)).count(),
        "rascunho": base.filter(models.Vistoria.status == "Em andamento").count(),
        "aguardando": sum(1 for v in base.options(joinedload(models.Vistoria.pedidos_assinatura)).filter(
            models.Vistoria.status == "Concluída").all() if v.situacao == "Aguardando assinatura"),
    }


@app.get("/api/vistorias/{vistoria_id}", response_model=schemas.VistoriaOut)
def detalhe_vistoria(
    vistoria_id: int,
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    vistoria = (
        db.query(models.Vistoria)
        .options(joinedload(models.Vistoria.corretor), joinedload(models.Vistoria.ambientes).joinedload(models.Ambiente.fotos), joinedload(models.Vistoria.ambientes).joinedload(models.Ambiente.itens), joinedload(models.Vistoria.documentos))
        .filter(models.Vistoria.id == vistoria_id)
        .first()
    )
    if not vistoria:
        raise HTTPException(status_code=404, detail="Vistoria não encontrada")
    return vistoria


# ---------------------- AMBIENTES ----------------------

@app.post("/api/vistorias/{vistoria_id}/ambientes", response_model=schemas.AmbienteOut)
def adicionar_ambiente(
    vistoria_id: int,
    ambiente: schemas.AmbienteIn,
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    _vistoria_editavel(db, vistoria_id, corretor_atual)

    if ambiente.id_cliente:  # reenvio (sinal ruim): devolve o que já foi criado
        existente = (
            db.query(models.Ambiente)
            .filter(models.Ambiente.vistoria_id == vistoria_id, models.Ambiente.id_cliente == ambiente.id_cliente)
            .first()
        )
        if existente:
            return existente

    dados_ambiente = ambiente.model_dump(exclude={"itens"})
    novo_ambiente = models.Ambiente(vistoria_id=vistoria_id, **dados_ambiente)
    db.add(novo_ambiente)
    db.commit()
    db.refresh(novo_ambiente)

    for item in ambiente.itens:
        novo_item = models.ItemAmbiente(ambiente_id=novo_ambiente.id, **item.model_dump())
        db.add(novo_item)
    db.commit()
    db.refresh(novo_ambiente)

    return novo_ambiente


@app.put("/api/ambientes/{ambiente_id}", response_model=schemas.AmbienteOut)
def editar_ambiente(
    ambiente_id: int,
    ambiente: schemas.AmbienteIn,
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    ambiente_existente = _ambiente_editavel(db, ambiente_id, corretor_atual)

    dados_ambiente = ambiente.model_dump(exclude={"itens", "id_cliente"})
    for campo, valor in dados_ambiente.items():
        setattr(ambiente_existente, campo, valor)

    db.query(models.ItemAmbiente).filter(models.ItemAmbiente.ambiente_id == ambiente_id).delete()
    for item in ambiente.itens:
        novo_item = models.ItemAmbiente(ambiente_id=ambiente_id, **item.model_dump())
        db.add(novo_item)

    db.commit()
    db.refresh(ambiente_existente)
    return ambiente_existente


@app.delete("/api/ambientes/{ambiente_id}")
def excluir_ambiente(
    ambiente_id: int,
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    ambiente = _ambiente_editavel(db, ambiente_id, corretor_atual)

    for foto in ambiente.fotos:
        if os.path.exists(foto.caminho_arquivo):
            os.remove(foto.caminho_arquivo)

    db.delete(ambiente)
    db.commit()
    return {"mensagem": "Ambiente excluído com sucesso."}


# ---------------------- FOTOS ----------------------

@app.post("/api/ambientes/{ambiente_id}/fotos", response_model=schemas.FotoOut)
def enviar_foto(
    ambiente_id: int,
    arquivo: UploadFile = File(...),
    id_cliente: Optional[str] = Query(None, max_length=40),
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    _ambiente_editavel(db, ambiente_id, corretor_atual)

    if id_cliente:  # reenvio (sinal ruim): devolve a foto já gravada em vez de duplicar
        existente = (
            db.query(models.Foto)
            .filter(models.Foto.ambiente_id == ambiente_id, models.Foto.id_cliente == id_cliente)
            .first()
        )
        if existente:
            return existente

    caminho_destino = salvar_upload_validado(arquivo, UPLOAD_DIR, TIPOS_IMAGEM_PERMITIDOS, TAMANHO_MAXIMO_IMAGEM)

    foto = models.Foto(ambiente_id=ambiente_id, caminho_arquivo=caminho_destino, id_cliente=id_cliente)
    db.add(foto)
    db.commit()
    db.refresh(foto)
    return foto


@app.get("/api/fotos/{foto_id}/arquivo")
def baixar_foto(
    foto_id: int,
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    """Entrega o arquivo da foto. Só funciona com um token válido — não existe mais pasta pública de uploads."""
    foto = db.query(models.Foto).filter(models.Foto.id == foto_id).first()
    if not foto or not os.path.exists(foto.caminho_arquivo):
        raise HTTPException(status_code=404, detail="Foto não encontrada")
    return FileResponse(foto.caminho_arquivo)


@app.delete("/api/fotos/{foto_id}")
def excluir_foto(
    foto_id: int,
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    foto = db.query(models.Foto).filter(models.Foto.id == foto_id).first()
    if not foto:
        raise HTTPException(status_code=404, detail="Foto não encontrada")
    _checar_vistoria_editavel(foto.ambiente.vistoria, corretor_atual)

    if os.path.exists(foto.caminho_arquivo):
        os.remove(foto.caminho_arquivo)

    db.delete(foto)
    db.commit()
    return {"mensagem": "Foto excluída com sucesso."}


# ---------------------- OBSERVAÇÕES GERAIS (texto + fotos) ----------------------
MAX_FOTOS_OBSERVACOES = 20


@app.put("/api/vistorias/{vistoria_id}/observacoes")
def salvar_observacoes(
    vistoria_id: int,
    dados: schemas.ObservacoesIn,
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    vistoria = _vistoria_editavel(db, vistoria_id, corretor_atual)
    vistoria.observacoes_gerais = (dados.observacoes_gerais or "").strip()
    db.commit()
    return {"mensagem": "Observações salvas."}


@app.post("/api/vistorias/{vistoria_id}/fotos-observacoes", response_model=schemas.FotoOut)
def enviar_foto_observacao(
    vistoria_id: int,
    arquivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    vistoria = _vistoria_editavel(db, vistoria_id, corretor_atual)
    if len(vistoria.fotos_observacoes) >= MAX_FOTOS_OBSERVACOES:
        raise HTTPException(status_code=400, detail=f"Limite de {MAX_FOTOS_OBSERVACOES} fotos nas observações gerais.")
    caminho = salvar_upload_validado(arquivo, UPLOAD_DIR, TIPOS_IMAGEM_PERMITIDOS, TAMANHO_MAXIMO_IMAGEM)
    foto = models.FotoObservacao(vistoria_id=vistoria_id, caminho_arquivo=caminho)
    db.add(foto)
    db.commit()
    db.refresh(foto)
    return foto


@app.get("/api/fotos-observacoes/{foto_id}/arquivo")
def baixar_foto_observacao(
    foto_id: int,
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    foto = db.query(models.FotoObservacao).filter(models.FotoObservacao.id == foto_id).first()
    if not foto or not os.path.exists(foto.caminho_arquivo):
        raise HTTPException(status_code=404, detail="Foto não encontrada")
    return FileResponse(foto.caminho_arquivo)


@app.delete("/api/fotos-observacoes/{foto_id}")
def excluir_foto_observacao(
    foto_id: int,
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    foto = db.query(models.FotoObservacao).filter(models.FotoObservacao.id == foto_id).first()
    if not foto:
        raise HTTPException(status_code=404, detail="Foto não encontrada")
    _checar_vistoria_editavel(foto.vistoria, corretor_atual)
    if os.path.exists(foto.caminho_arquivo):
        os.remove(foto.caminho_arquivo)
    db.delete(foto)
    db.commit()
    return {"mensagem": "Foto excluída com sucesso."}


# ---------------------- DOCUMENTOS (RG/CPF proprietário e inquilino, contrato...) ----------------------

@app.post("/api/vistorias/{vistoria_id}/documentos", response_model=schemas.DocumentoOut)
def enviar_documento(
    vistoria_id: int,
    tipo_documento: str,
    arquivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    _vistoria_editavel(db, vistoria_id, corretor_atual)

    caminho_destino = salvar_upload_validado(arquivo, UPLOAD_DIR, TIPOS_DOCUMENTO_PERMITIDOS, TAMANHO_MAXIMO_DOCUMENTO)

    documento = models.Documento(
        vistoria_id=vistoria_id, tipo_documento=tipo_documento[:60], caminho_arquivo=caminho_destino
    )
    db.add(documento)
    db.commit()
    db.refresh(documento)
    return documento


@app.get("/api/documentos/{documento_id}/arquivo")
def baixar_documento(
    documento_id: int,
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    documento = db.query(models.Documento).filter(models.Documento.id == documento_id).first()
    if not documento or not os.path.exists(documento.caminho_arquivo):
        raise HTTPException(status_code=404, detail="Documento não encontrado")
    return FileResponse(documento.caminho_arquivo)


# ---------------------- FINALIZAÇÃO / PDF ----------------------

@app.post("/api/vistorias/{vistoria_id}/finalizar")
def finalizar_vistoria(
    vistoria_id: int,
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    vistoria = (
        db.query(models.Vistoria)
        .options(
            joinedload(models.Vistoria.corretor),
            joinedload(models.Vistoria.ambientes).joinedload(models.Ambiente.fotos),
            joinedload(models.Vistoria.ambientes).joinedload(models.Ambiente.itens),
            joinedload(models.Vistoria.documentos),
            joinedload(models.Vistoria.vistoria_entrada),
        )
        .filter(models.Vistoria.id == vistoria_id)
        .first()
    )
    _checar_vistoria_editavel(vistoria, corretor_atual)

    try:
        caminho_pdf = gerar_pdf_vistoria(vistoria)
    except Exception:
        logging.getLogger("uvicorn.error").exception("Falha ao gerar o PDF da vistoria %s", vistoria_id)
        raise HTTPException(
            status_code=500,
            detail="Não foi possível gerar o PDF desta vistoria. Tente de novo; se persistir, avise o administrador.",
        )
    vistoria.pdf_path = caminho_pdf
    vistoria.status = "Concluída"
    if not vistoria.concluida_em:  # reedição não "conta" como uma vistoria nova
        vistoria.concluida_em = datetime.utcnow()
    db.commit()

    return {"mensagem": "Vistoria finalizada com sucesso."}


# Reabrir uma vistoria JÁ CONCLUÍDA para editar: exige a senha de quem está logado
# (dono da vistoria ou administrador). Erros seguidos bloqueiam por alguns minutos.
_falhas_reabertura: dict = {}
MAX_FALHAS_REABERTURA = 5
BLOQUEIO_REABERTURA_SEG = 300


@app.post("/api/vistorias/{vistoria_id}/reabrir")
def reabrir_vistoria(
    vistoria_id: int,
    dados: schemas.ConfirmarSenhaIn,
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    vistoria = db.query(models.Vistoria).filter(models.Vistoria.id == vistoria_id).first()
    if not vistoria:
        raise HTTPException(status_code=404, detail="Vistoria não encontrada")
    if vistoria.corretor_id != corretor_atual.id and not corretor_atual.administrador:
        raise HTTPException(status_code=403, detail="Esta vistoria pertence a outro corretor.")
    if vistoria.status != "Concluída":
        raise HTTPException(status_code=409, detail="Esta vistoria não está concluída.")
    if vistoria.concluida_fora_app_em:
        raise HTTPException(status_code=409, detail="Esta vistoria já foi concluída e não pode mais ser alterada.")

    ativo = _pedido_ativo(vistoria)
    if ativo and ativo.status == "Concluído":
        raise HTTPException(status_code=409, detail="Este laudo já foi assinado por todos e não pode mais ser alterado.")
    if ativo:
        raise HTTPException(
            status_code=409,
            detail="Este laudo já foi enviado para assinatura. Cancele o pedido de assinatura antes de editar.",
        )

    agora = time.time()
    falhas, desde = _falhas_reabertura.get(corretor_atual.id, (0, agora))
    if falhas >= MAX_FALHAS_REABERTURA and agora - desde < BLOQUEIO_REABERTURA_SEG:
        raise HTTPException(status_code=429, detail="Muitas tentativas incorretas. Aguarde alguns minutos.")
    if agora - desde >= BLOQUEIO_REABERTURA_SEG:
        falhas = 0
    if not dados.senha or not auth.verificar_senha(dados.senha, corretor_atual.senha_hash, corretor_atual.senha_salt):
        _falhas_reabertura[corretor_atual.id] = (falhas + 1, desde if falhas else agora)
        raise HTTPException(status_code=403, detail="Senha incorreta. A vistoria não foi reaberta.")
    _falhas_reabertura.pop(corretor_atual.id, None)

    vistoria.status = "Em andamento"
    vistoria.reaberta_em = datetime.utcnow()
    db.commit()
    return {"mensagem": "Vistoria reaberta para edição. Ao terminar, finalize de novo para gerar o PDF atualizado."}


@app.post("/api/vistorias/{vistoria_id}/concluir-sem-assinatura")
def concluir_sem_assinatura(
    vistoria_id: int,
    dados: schemas.ConfirmarSenhaIn,
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    """Dá a vistoria como concluída sem assinatura digital (laudo assinado fora do app).
    Exige a senha de quem está logado; depois disso o laudo não pode mais ser alterado."""
    vistoria = db.query(models.Vistoria).filter(models.Vistoria.id == vistoria_id).first()
    if not vistoria:
        raise HTTPException(status_code=404, detail="Vistoria não encontrada")
    if vistoria.corretor_id != corretor_atual.id and not corretor_atual.administrador:
        raise HTTPException(status_code=403, detail="Esta vistoria pertence a outro corretor.")
    if vistoria.status != "Concluída" or not vistoria.pdf_path:
        raise HTTPException(status_code=409, detail="Finalize a vistoria para gerar o laudo antes de concluir.")
    if vistoria.situacao == "Concluída":
        raise HTTPException(status_code=409, detail="Esta vistoria já está concluída.")
    ativo = _pedido_ativo(vistoria)
    if ativo and ativo.status in ("Aguardando", "Concluído"):
        raise HTTPException(
            status_code=409,
            detail="Há um pedido de assinatura em andamento. Cancele o pedido antes de concluir sem assinatura digital.",
        )

    agora = time.time()
    falhas, desde = _falhas_reabertura.get(corretor_atual.id, (0, agora))
    if falhas >= MAX_FALHAS_REABERTURA and agora - desde < BLOQUEIO_REABERTURA_SEG:
        raise HTTPException(status_code=429, detail="Muitas tentativas incorretas. Aguarde alguns minutos.")
    if agora - desde >= BLOQUEIO_REABERTURA_SEG:
        falhas = 0
    if not dados.senha or not auth.verificar_senha(dados.senha, corretor_atual.senha_hash, corretor_atual.senha_salt):
        _falhas_reabertura[corretor_atual.id] = (falhas + 1, desde if falhas else agora)
        raise HTTPException(status_code=403, detail="Senha incorreta. A vistoria não foi concluída.")
    _falhas_reabertura.pop(corretor_atual.id, None)

    vistoria.concluida_fora_app_em = datetime.utcnow()
    db.commit()
    return {"mensagem": "Vistoria concluída sem assinatura digital."}


@app.get("/api/vistorias/{vistoria_id}/pdf")
def baixar_pdf(
    vistoria_id: int,
    original: bool = Query(False),
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    vistoria = db.query(models.Vistoria).filter(models.Vistoria.id == vistoria_id).first()
    if not vistoria or not vistoria.pdf_path or not os.path.exists(vistoria.pdf_path):
        raise HTTPException(status_code=404, detail="PDF ainda não foi gerado para esta vistoria")
    caminho = vistoria.pdf_path
    if not original:
        for pedido in vistoria.pedidos_assinatura:
            if pedido.status != "Concluído":
                continue
            if pedido.pdf_assinado_path and os.path.exists(pedido.pdf_assinado_path):
                caminho = pedido.pdf_assinado_path
            else:
                # Todos assinaram, mas o PDF final (com assinaturas e certificado) ainda não chegou:
                # não entrega o laudo sem assinaturas como se fosse o assinado.
                raise HTTPException(
                    status_code=409,
                    detail="O laudo assinado ainda está sendo preparado pela plataforma de assinatura. Abra a tela de assinatura, toque em Conferir de novo e tente baixar em instantes.",
                )
    return FileResponse(caminho, media_type="application/pdf", filename=os.path.basename(caminho))


# Exclusão: só administrador. Vistoria CONCLUÍDA exige ainda a senha do administrador
# logado (evita exclusão por engano). Erros seguidos bloqueiam por um tempo.
_falhas_exclusao: dict = {}
MAX_FALHAS_EXCLUSAO = 5
BLOQUEIO_EXCLUSAO_SEG = 300


@app.delete("/api/vistorias/{vistoria_id}")
def excluir_vistoria(
    vistoria_id: int,
    dados: Optional[schemas.ConfirmarSenhaIn] = None,
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    # Só o administrador pode excluir vistorias (checado antes de qualquer outra coisa).
    if not corretor_atual.administrador:
        raise HTTPException(status_code=403, detail="Somente o administrador pode excluir vistorias.")
    vistoria = (
        db.query(models.Vistoria)
        .options(
            joinedload(models.Vistoria.ambientes).joinedload(models.Ambiente.fotos),
            joinedload(models.Vistoria.documentos),
            joinedload(models.Vistoria.fotos_observacoes),
        )
        .filter(models.Vistoria.id == vistoria_id)
        .first()
    )
    if not vistoria:
        raise HTTPException(status_code=404, detail="Vistoria não encontrada")

    if vistoria.status == "Concluída":
        agora = time.time()
        falhas, desde = _falhas_exclusao.get(corretor_atual.id, (0, agora))
        if falhas >= MAX_FALHAS_EXCLUSAO and agora - desde < BLOQUEIO_EXCLUSAO_SEG:
            raise HTTPException(status_code=429, detail="Muitas tentativas incorretas. Aguarde alguns minutos.")
        if agora - desde >= BLOQUEIO_EXCLUSAO_SEG:
            falhas = 0
        senha = dados.senha if dados else ""
        if not senha:
            raise HTTPException(status_code=403, detail="Digite sua senha para excluir uma vistoria concluída.")
        if not auth.verificar_senha(senha, corretor_atual.senha_hash, corretor_atual.senha_salt):
            _falhas_exclusao[corretor_atual.id] = (falhas + 1, desde if falhas else agora)
            raise HTTPException(status_code=403, detail="Senha incorreta. A vistoria não foi excluída.")
        _falhas_exclusao.pop(corretor_atual.id, None)

    for ambiente in vistoria.ambientes:
        for foto in ambiente.fotos:
            if os.path.exists(foto.caminho_arquivo):
                os.remove(foto.caminho_arquivo)

    for documento in vistoria.documentos:
        if os.path.exists(documento.caminho_arquivo):
            os.remove(documento.caminho_arquivo)

    for foto_obs in vistoria.fotos_observacoes:
        if os.path.exists(foto_obs.caminho_arquivo):
            os.remove(foto_obs.caminho_arquivo)

    if vistoria.pdf_path and os.path.exists(vistoria.pdf_path):
        os.remove(vistoria.pdf_path)

    for pedido in vistoria.pedidos_assinatura:
        if pedido.status in ("Aguardando", "Recusado") and autentique.configurado():
            try:
                autentique.remover_documento(pedido.autentique_id)
            except autentique.ErroAutentique:
                logging.getLogger("uvicorn.error").warning("Não removeu o documento %s na Autentique", pedido.autentique_id)
        if pedido.pdf_assinado_path and os.path.exists(pedido.pdf_assinado_path):
            os.remove(pedido.pdf_assinado_path)
    leve = os.path.join(config.REPORTS_DIR, f"vistoria_{vistoria.id}_leve.pdf")
    if os.path.exists(leve):
        os.remove(leve)

    db.delete(vistoria)
    db.commit()
    return {"mensagem": "Vistoria excluída com sucesso."}



# A assinatura eletrônica fica em routers/assinatura.py
app.include_router(assinatura_router.router)

# ---------------------- FRONTEND ----------------------
# IMPORTANTE: este mount fica por último, depois de todas as rotas /api.
# Ele serve index.html, style.css, js/ e o logo (assets/) diretamente na
# raiz do site. Note que a pasta "static/uploads" NÃO é mais montada aqui —
# fotos e documentos só saem pelas rotas protegidas acima.
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
