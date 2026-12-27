"""
config.py
Caminhos e modo de execução, definidos por variáveis de ambiente.

Na hospedagem (Railway), o disco do serviço é APAGADO a cada novo deploy.
Por isso o banco, as fotos e os PDFs precisam ficar num volume persistente
(ex.: montado em /data). Defina DATA_DIR=/data (ou deixe o Railway definir
RAILWAY_VOLUME_MOUNT_PATH automaticamente ao anexar um volume).

No computador (desenvolvimento), sem DATA_DIR, tudo continua dentro da pasta
backend, como antes.
"""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

_pasta_env = os.environ.get("DATA_DIR") or os.environ.get("RAILWAY_VOLUME_MOUNT_PATH")
DATA_DIR = os.path.abspath(_pasta_env) if _pasta_env else None

if DATA_DIR:
    DB_PATH = os.path.join(DATA_DIR, "vistorias.db")
    UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
    REPORTS_DIR = os.path.join(DATA_DIR, "reports")
else:
    DB_PATH = os.path.join(BASE_DIR, "vistorias.db")
    UPLOAD_DIR = os.path.join(BASE_DIR, "static", "uploads")
    REPORTS_DIR = os.path.join(BASE_DIR, "reports")

# Produção = AMBIENTE=producao ou rodando dentro do Railway.
EM_PRODUCAO = os.environ.get("AMBIENTE") == "producao" or bool(os.environ.get("RAILWAY_ENVIRONMENT"))
ARMAZENAMENTO_PERSISTENTE = DATA_DIR is not None

# Trava: em produção sem pasta persistente, os laudos sumiriam no próximo deploy.
if EM_PRODUCAO and not ARMAZENAMENTO_PERSISTENTE and os.environ.get("PERMITIR_SEM_VOLUME") != "1":
    raise RuntimeError(
        "Em produção, defina DATA_DIR (ex.: /data) apontando para um volume persistente. "
        "Sem isso, o banco, as fotos e os PDFs seriam apagados a cada deploy."
    )

for _pasta in (os.path.dirname(DB_PATH), UPLOAD_DIR, REPORTS_DIR):
    os.makedirs(_pasta, exist_ok=True)
