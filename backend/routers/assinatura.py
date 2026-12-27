"""
routers/assinatura.py
Rotas e funções da assinatura eletrônica (Assinafy ou Autentique).
Separado do main.py só para organizar: o comportamento é o mesmo.
"""
import logging
import os
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session, joinedload

import autentique as _autentique_mod
import config
import models
import schemas
from database import get_db
from deps import autentique, obter_corretor_logado
from pdf_generator import gerar_pdf_vistoria

router = APIRouter()


# ---------------------- ASSINATURA ELETRÔNICA (plataforma configurada) ----------------------
# O app envia o laudo em PDF para a Autentique, que colhe as assinaturas (e-mail, IP, data/hora,
# certificado, se houver) e devolve o PDF assinado. Nada de assinatura desenhada: a validade
# jurídica vem da plataforma.

PAPEIS_ASSINATURA = ("Proprietário", "Inquilino", "Corretor")
_RE_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")
INTERVALO_CONSULTA_SEG = 10


def _pedido_ativo(vistoria):
    for pedido in reversed(vistoria.pedidos_assinatura or []):
        if pedido.status != "Cancelado":
            return pedido
    return None


def _data_autentique(valor):
    """'2026-12-10T14:03:11.000000Z' -> datetime UTC sem fuso (como o resto do banco)."""
    if not valor:
        return None
    try:
        return datetime.fromisoformat(str(valor).replace("Z", "+00:00")).astimezone(timezone.utc).replace(tzinfo=None)
    except ValueError:
        return None


def _pedido_out(pedido) -> dict:
    return {
        "id": pedido.id,
        "status": pedido.status,
        "teste": bool(pedido.teste),
        "criado_em": pedido.criado_em,
        "concluido_em": pedido.concluido_em,
        "arquivo_assinado_disponivel": bool(pedido.pdf_assinado_path and os.path.exists(pedido.pdf_assinado_path)),
        "signatarios": pedido.signatarios,
    }


def _sincronizar_pedido(db, pedido) -> None:
    """Consulta a Autentique e atualiza quem já viu/assinou; ao concluir, baixa o PDF assinado."""
    doc = autentique.consultar_documento(pedido.autentique_id)
    por_id = {s.public_id: s for s in pedido.signatarios}
    for ass in doc.get("signatures") or []:
        sig = por_id.get(ass.get("public_id"))
        if not sig:
            continue
        sig.visualizado_em = _data_autentique((ass.get("viewed") or {}).get("created_at")) or sig.visualizado_em
        sig.assinado_em = _data_autentique((ass.get("signed") or {}).get("created_at")) or sig.assinado_em
        sig.recusado_em = _data_autentique((ass.get("rejected") or {}).get("created_at")) or sig.recusado_em
    if doc.get("concluido"):  # a plataforma informa que o documento terminou (todos assinaram)
        for sig in pedido.signatarios:
            sig.assinado_em = sig.assinado_em or datetime.utcnow()
    if doc.get("recusado") and not any(s.assinado_em for s in pedido.signatarios):
        for sig in pedido.signatarios:
            sig.recusado_em = sig.recusado_em or datetime.utcnow()
    todos = bool(pedido.signatarios) and all(s.assinado_em for s in pedido.signatarios)
    if todos:
        pedido.status = "Concluído"
        pedido.concluido_em = pedido.concluido_em or datetime.utcnow()
    elif any(s.recusado_em for s in pedido.signatarios):
        pedido.status = "Recusado"
    else:
        pedido.status = "Aguardando"
    pedido.consultado_em = datetime.utcnow()

    if pedido.status == "Concluído" and not (pedido.pdf_assinado_path and os.path.exists(pedido.pdf_assinado_path)):
        url = (doc.get("files") or {}).get("signed")
        if url:
            destino = os.path.join(config.REPORTS_DIR, f"vistoria_{pedido.vistoria_id}_assinado.pdf")
            try:
                autentique.baixar_arquivo(url, destino)
                pedido.pdf_assinado_path = destino
            except autentique.ErroAutentique:
                logging.getLogger("uvicorn.error").warning("Não baixou o PDF assinado do pedido %s", pedido.id)
    db.commit()


def _vistoria_para_assinatura(db, vistoria_id, corretor, exigir_dono=True):
    vistoria = (
        db.query(models.Vistoria)
        .options(joinedload(models.Vistoria.pedidos_assinatura).joinedload(models.PedidoAssinatura.signatarios))
        .filter(models.Vistoria.id == vistoria_id)
        .first()
    )
    if not vistoria:
        raise HTTPException(status_code=404, detail="Vistoria não encontrada")
    if exigir_dono and vistoria.corretor_id != corretor.id and not corretor.administrador:
        raise HTTPException(status_code=403, detail="Esta vistoria pertence a outro corretor.")
    return vistoria


@router.get("/api/assinatura/situacao")
def situacao_assinatura_digital(corretor_atual: models.Corretor = Depends(obter_corretor_logado)):
    """Para o app saber se a integração está pronta e se está em modo de teste."""
    return {"configurado": autentique.configurado(), "teste": autentique.modo_teste(),
            "presencial": autentique is _autentique_mod, "limite_mb": round(autentique.tamanho_maximo_bytes() / (1024 * 1024))}


def _enviar_documento_para_assinatura(db, vistoria, limpos):
    """Prepara o PDF (cópia leve se passar do limite), cria o documento na plataforma e devolve o retorno.
    Preenche public_id e link de cada item de `limpos`. Lança HTTPException em caso de erro."""
    vistoria_id = vistoria.id
    caminho_envio = vistoria.pdf_path
    limite = autentique.tamanho_maximo_bytes()
    if os.path.getsize(caminho_envio) > limite:
        # Plano com limite menor (ex.: grátis = 5 MB): envia uma cópia com fotos mais leves.
        # O laudo completo continua guardado e disponível para baixar no app.
        completa = (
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
        try:
            caminho_envio = gerar_pdf_vistoria(completa, leve=True)
        except Exception:
            logging.getLogger("uvicorn.error").exception("Falha ao gerar a versão leve do laudo %s", vistoria_id)
            raise HTTPException(status_code=500, detail="Não foi possível preparar o laudo para assinatura. Tente de novo.")
        if os.path.getsize(caminho_envio) > limite:
            mb = round(limite / (1024 * 1024), 1)
            raise HTTPException(
                status_code=413,
                detail=f"Mesmo com fotos reduzidas, o laudo passa de {mb:g} MB (limite do plano de assinatura). "
                       "Isso costuma acontecer com contratos em PDF anexados; reduza o anexo ou use um plano com limite maior.",
            )

    try:
        criado = autentique.criar_documento(f"Laudo de vistoria nº {vistoria.id} - {vistoria.endereco}", caminho_envio, limpos)
        devolvidos = list(criado["signatures"])
        if len(devolvidos) != len(limpos):
            raise autentique.ErroAutentique("A Autentique devolveu um número diferente de assinantes.")
        for pos, sig in enumerate(limpos):
            ret = None
            for cand in devolvidos:  # casa por e-mail (ou nome, se presencial); senão, pela ordem
                if sig["email"] and (cand.get("email") or "").lower() == sig["email"]:
                    ret = cand
                    break
                if not sig["email"] and not cand.get("email") and (cand.get("name") or "") == sig["nome"]:
                    ret = cand
                    break
            if ret is None:
                ret = criado["signatures"][pos]
            devolvidos.remove(ret) if ret in devolvidos else None
            sig["public_id"] = ret.get("public_id")
            sig["link"] = ret.get("link") or ""
            if sig["email"] == "" and not sig["link"] and sig["public_id"]:
                sig["link"] = autentique.criar_link(sig["public_id"])
    except autentique.ErroAutentique as e:
        logging.getLogger("uvicorn.error").warning("Falha ao enviar vistoria %s para assinatura: %s", vistoria_id, e)
        raise HTTPException(status_code=502, detail=str(e))
    return criado


@router.post("/api/vistorias/{vistoria_id}/assinatura", response_model=schemas.PedidoAssinaturaOut)
def enviar_para_assinatura(
    vistoria_id: int,
    dados: schemas.PedidoAssinaturaIn,
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    vistoria = _vistoria_para_assinatura(db, vistoria_id, corretor_atual)
    if vistoria.status != "Concluída" or not vistoria.pdf_path or not os.path.exists(vistoria.pdf_path):
        raise HTTPException(status_code=409, detail="Finalize a vistoria para gerar o laudo antes de enviar para assinatura.")
    if _pedido_ativo(vistoria):
        raise HTTPException(status_code=409, detail="Este laudo já tem um pedido de assinatura. Cancele-o para enviar de novo.")
    if vistoria.concluida_fora_app_em:
        raise HTTPException(status_code=409, detail="Esta vistoria já foi concluída sem assinatura digital.")
    if not autentique.configurado():
        raise HTTPException(status_code=503, detail="A assinatura digital ainda não foi configurada. Avise o administrador.")

    if not 1 <= len(dados.signatarios) <= 4:
        raise HTTPException(status_code=422, detail="Informe de 1 a 4 pessoas para assinar.")
    limpos, emails = [], set()
    for sig in dados.signatarios:
        nome = (sig.nome or "").strip()
        email = (sig.email or "").strip().lower()
        if sig.papel not in PAPEIS_ASSINATURA:
            raise HTTPException(status_code=422, detail="Papel de assinante inválido.")
        if not nome or len(nome) > 150:
            raise HTTPException(status_code=422, detail=f"Informe o nome de quem vai assinar como {sig.papel}.")
        if not sig.presencial:
            if not _RE_EMAIL.match(email) or len(email) > 150:
                raise HTTPException(status_code=422, detail=f"E-mail inválido para {sig.papel}.")
            if email in emails:
                raise HTTPException(status_code=422, detail="Cada pessoa precisa de um e-mail diferente.")
            emails.add(email)
        limpos.append({"papel": sig.papel, "nome": nome, "email": "" if sig.presencial else email})

    criado = _enviar_documento_para_assinatura(db, vistoria, limpos)

    pedido = models.PedidoAssinatura(
        vistoria_id=vistoria.id, autentique_id=criado["id"], status="Aguardando",
        teste=1 if autentique.modo_teste() else 0, criado_por_id=corretor_atual.id,
    )
    for sig in limpos:
        pedido.signatarios.append(models.Signatario(
            papel=sig["papel"], nome=sig["nome"], email=sig["email"],
            public_id=sig.get("public_id"), link=sig.get("link"),
        ))
    db.add(pedido)
    db.commit()
    db.refresh(pedido)
    return _pedido_out(pedido)


@router.put("/api/vistorias/{vistoria_id}/assinatura/signatarios/{signatario_id}", response_model=schemas.PedidoAssinaturaOut)
def corrigir_signatario(
    vistoria_id: int,
    signatario_id: int,
    dados: schemas.SignatarioCorrecaoIn,
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    """
    Corrige o e-mail (e, se quiser, o nome) de quem ainda não assinou.
    As plataformas não permitem trocar o e-mail de um documento já enviado; então o app cria um documento novo
    com os dados corrigidos e só depois remove o antigo (os links antigos deixam de valer).
    Só vale enquanto NINGUÉM assinou: uma assinatura feita não pode ser transferida para o documento novo.
    """
    vistoria = _vistoria_para_assinatura(db, vistoria_id, corretor_atual)
    pedido = _pedido_ativo(vistoria)
    if not pedido:
        raise HTTPException(status_code=404, detail="Não há pedido de assinatura para corrigir.")
    if pedido.status != "Aguardando":
        raise HTTPException(status_code=409, detail="Só dá para corrigir enquanto o pedido está aguardando assinaturas.")
    alvo = next((s for s in pedido.signatarios if s.id == signatario_id), None)
    if not alvo:
        raise HTTPException(status_code=404, detail="Assinante não encontrado neste pedido.")
    if alvo.assinado_em:
        raise HTTPException(status_code=409, detail="Esta pessoa já assinou; o e-mail não pode mais ser alterado.")
    if any(s.assinado_em for s in pedido.signatarios):
        raise HTTPException(
            status_code=409,
            detail="Outra pessoa já assinou. Corrigir o e-mail cria um documento novo e a assinatura feita seria perdida. "
                   "Cancele o pedido e envie de novo, se for isso mesmo que você quer.",
        )
    if not autentique.configurado():
        raise HTTPException(status_code=503, detail="A assinatura digital ainda não foi configurada. Avise o administrador.")

    email = (dados.email or "").strip().lower()
    nome = (dados.nome or alvo.nome or "").strip()
    if not _RE_EMAIL.match(email) or len(email) > 150:
        raise HTTPException(status_code=422, detail="Informe um e-mail válido.")
    if not nome or len(nome) > 150:
        raise HTTPException(status_code=422, detail="Informe o nome de quem vai assinar.")
    if email == (alvo.email or "").lower() and nome == alvo.nome:
        raise HTTPException(status_code=422, detail="O e-mail é o mesmo que já foi enviado. Digite o e-mail correto.")
    for outro in pedido.signatarios:
        if outro.id != alvo.id and (outro.email or "").lower() == email:
            raise HTTPException(status_code=422, detail="Cada pessoa precisa de um e-mail diferente.")

    ordem = list(pedido.signatarios)
    limpos = [
        {"papel": s.papel, "nome": nome if s.id == alvo.id else s.nome,
         "email": email if s.id == alvo.id else (s.email or "")}
        for s in ordem
    ]
    id_antigo = pedido.autentique_id
    criado = _enviar_documento_para_assinatura(db, vistoria, limpos)  # se falhar, o pedido antigo continua intacto

    pedido.autentique_id = criado["id"]
    pedido.consultado_em = None
    for sig, novo in zip(ordem, limpos):
        sig.nome = novo["nome"]
        sig.email = novo["email"]
        sig.public_id = novo.get("public_id")
        sig.link = novo.get("link") or ""
        sig.visualizado_em = sig.assinado_em = sig.recusado_em = None
    db.commit()
    try:
        autentique.remover_documento(id_antigo)
    except autentique.ErroAutentique as e:
        logging.getLogger("uvicorn.error").warning("Pedido %s corrigido, mas o documento antigo %s não foi removido: %s", pedido.id, id_antigo, e)
    db.refresh(pedido)
    return _pedido_out(pedido)


@router.get("/api/vistorias/{vistoria_id}/assinatura")
def ver_assinatura(
    vistoria_id: int,
    atualizar: bool = Query(False),
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    vistoria = _vistoria_para_assinatura(db, vistoria_id, corretor_atual, exigir_dono=False)
    pedido = _pedido_ativo(vistoria)
    if not pedido:
        return {"pedido": None}
    precisa = pedido.status in ("Aguardando", "Recusado") or (
        pedido.status == "Concluído" and not (pedido.pdf_assinado_path and os.path.exists(pedido.pdf_assinado_path))
    )
    recente = pedido.consultado_em and (datetime.utcnow() - pedido.consultado_em).total_seconds() < INTERVALO_CONSULTA_SEG
    if atualizar and precisa and not recente and autentique.configurado():
        try:
            _sincronizar_pedido(db, pedido)
        except autentique.ErroAutentique as e:
            logging.getLogger("uvicorn.error").warning("Consulta de assinatura falhou (pedido %s): %s", pedido.id, e)
            raise HTTPException(status_code=502, detail=str(e))
    return {"pedido": _pedido_out(pedido)}


@router.post("/api/vistorias/{vistoria_id}/assinatura/cancelar")
def cancelar_assinatura(
    vistoria_id: int,
    db: Session = Depends(get_db),
    corretor_atual: models.Corretor = Depends(obter_corretor_logado),
):
    vistoria = _vistoria_para_assinatura(db, vistoria_id, corretor_atual)
    pedido = _pedido_ativo(vistoria)
    if not pedido:
        raise HTTPException(status_code=404, detail="Não há pedido de assinatura para cancelar.")
    if pedido.status == "Concluído":
        raise HTTPException(status_code=409, detail="O laudo já foi assinado por todos; o pedido não pode ser cancelado.")
    try:
        autentique.remover_documento(pedido.autentique_id)
    except autentique.ErroAutentique as e:
        raise HTTPException(status_code=502, detail=str(e))
    pedido.status = "Cancelado"
    db.commit()
    return {"mensagem": "Pedido de assinatura cancelado. Os links enviados deixam de valer."}


@router.post("/api/assinatura/webhook")
@router.post("/api/autentique/webhook")
async def webhook_autentique(request: Request, db: Session = Depends(get_db)):
    """Aviso automático da Autentique. Só vale com AUTENTIQUE_WEBHOOK_SECRET e HMAC correto;
    o conteúdo não é confiado: serve só para disparar uma consulta oficial ao documento."""
    corpo = await request.body()
    if not autentique.assinatura_webhook_valida(corpo, (request.headers.get("x-autentique-signature", "") or request.query_params.get("token", ""))):
        raise HTTPException(status_code=401, detail="Assinatura inválida")
    texto = corpo.decode("utf-8", errors="ignore")
    for pedido in db.query(models.PedidoAssinatura).filter(models.PedidoAssinatura.status.in_(("Aguardando", "Recusado"))).all():
        if pedido.autentique_id in texto:
            try:
                _sincronizar_pedido(db, pedido)
            except autentique.ErroAutentique:
                logging.getLogger("uvicorn.error").warning("Webhook: falha ao sincronizar o pedido %s", pedido.id)
    return {"ok": True}
