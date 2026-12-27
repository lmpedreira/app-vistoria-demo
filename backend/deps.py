"""
deps.py
Peças compartilhadas pelas rotas: login obrigatório e escolha da plataforma de assinatura.
"""
import os
from typing import Optional

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

import assinafy as _assinafy_mod
import autentique as _autentique_mod
import auth
import models
from database import get_db

# Plataforma de assinatura em uso: "assinafy" (padrão) ou "autentique" (ASSINATURA_PROVEDOR na Railway)
autentique = _autentique_mod if os.environ.get("ASSINATURA_PROVEDOR", "assinafy").strip().lower() == "autentique" else _assinafy_mod


def obter_corretor_logado(
    authorization: Optional[str] = Header(None), db: Session = Depends(get_db)
) -> models.Corretor:
    """
    Dependency do FastAPI usada em (quase) toda rota da API: exige o
    cabeçalho "Authorization: Bearer <token>", valida o token e devolve o
    corretor correspondente. Se o token faltar, for inválido/expirado, ou o
    corretor tiver sido desativado, a rota nem chega a executar — a pessoa
    recebe 401 (não autorizado) na hora.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Não autenticado. Faça login novamente.")

    token = authorization.removeprefix("Bearer ").strip()
    corretor_id = auth.validar_token(token)
    if corretor_id is None:
        raise HTTPException(status_code=401, detail="Sessão expirada ou inválida. Faça login novamente.")

    corretor = db.query(models.Corretor).filter(models.Corretor.id == corretor_id).first()
    if not corretor or not corretor.ativo:
        raise HTTPException(status_code=401, detail="Acesso não autorizado.")

    return corretor
