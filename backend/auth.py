"""
auth.py
Autenticação dos corretores: hash de senha (sem nenhuma biblioteca externa
pesada, só a própria biblioteca padrão do Python) e emissão/validação de
token JWT para proteger as rotas da API.

Por que não guardar a senha "pura" no banco?
Se o banco de dados vazar ou for acessado indevidamente, uma senha em texto
puro expõe login de verdade das pessoas (que muitas vezes reusam a mesma
senha em outros sites). Guardando só o hash, mesmo com acesso ao banco não
dá pra descobrir a senha original.
"""
import os
import hmac
import hashlib
import secrets
import time
import jwt

import config

# ---------------------------------------------------------------------------
# IMPORTANTE PARA PRODUÇÃO: defina a variável de ambiente JWT_SECRET_KEY com
# um valor longo e aleatório antes de colocar o app no ar (ex: no painel do
# serviço de hospedagem). Se não for definida, um valor de desenvolvimento é
# usado — ok para testar no seu computador, mas NUNCA use o valor padrão
# abaixo numa versão publicada na internet.
# ---------------------------------------------------------------------------
CHAVE_PADRAO_DESENVOLVIMENTO = "chave-apenas-para-desenvolvimento-trocar-em-producao"
JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", CHAVE_PADRAO_DESENVOLVIMENTO)

# Trava de segurança: em produção (AMBIENTE=producao ou Railway) o servidor se recusa a
# subir com a chave padrão ou com uma chave curta.
if config.EM_PRODUCAO and (JWT_SECRET_KEY == CHAVE_PADRAO_DESENVOLVIMENTO or len(JWT_SECRET_KEY) < 32):
    raise RuntimeError("Em produção, defina JWT_SECRET_KEY com pelo menos 32 caracteres aleatórios.")
JWT_ALGORITHM = "HS256"
JWT_EXPIRACAO_SEGUNDOS = 60 * 60 * 12  # 12 horas de sessão


def gerar_hash_senha(senha: str) -> tuple[str, str]:
    """Gera (hash, sal) para uma senha nova. Guarde as duas colunas no banco."""
    sal = secrets.token_hex(16)
    hash_bytes = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), sal.encode("utf-8"), 200_000)
    return hash_bytes.hex(), sal


def verificar_senha(senha_digitada: str, hash_salvo: str, sal_salvo: str) -> bool:
    """Confere se a senha digitada no login bate com o hash guardado."""
    hash_calculado = hashlib.pbkdf2_hmac(
        "sha256", senha_digitada.encode("utf-8"), sal_salvo.encode("utf-8"), 200_000
    ).hex()
    # compare_digest evita "timing attack" (alguém medir o tempo de resposta
    # pra tentar adivinhar a senha caractere por caractere)
    return hmac.compare_digest(hash_calculado, hash_salvo)


def criar_token(corretor_id: int) -> str:
    agora = int(time.time())
    payload = {
        "sub": str(corretor_id),
        "iat": agora,
        "exp": agora + JWT_EXPIRACAO_SEGUNDOS,
    }
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def validar_token(token: str):
    """Retorna o id do corretor se o token for válido, ou None se inválido/expirado."""
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        return int(payload["sub"])
    except jwt.PyJWTError:
        return None
