"""
assinafy.py
Integração com a Assinafy (assinatura eletrônica) pela API REST v1.
Expõe as MESMAS funções do autentique.py, então o main.py escolhe um dos dois sem mudar o fluxo.

Variáveis de ambiente (definidas na Railway, nunca no código):
  ASSINAFY_API_KEY        chave da API (painel da Assinafy)
  ASSINAFY_ACCOUNT_ID     ID da conta (aparece no painel / na documentação da API)
  ASSINAFY_API_URL        (opcional) outra base de API, ex. a de testes; padrão = produção.
                          Se for diferente da produção, o app trata como MODO DE TESTE.
  ASSINAFY_WEBHOOK_TOKEN  (opcional) palavra secreta; o webhook deve ser cadastrado como
                          https://SEU-APP/api/assinatura/webhook?token=ESSA_PALAVRA
  ASSINATURA_MAX_MB       tamanho máximo do PDF (padrão 25, limite da Assinafy)

ATENÇÃO: escrita a partir da documentação pública dos SDKs oficiais, ainda sem teste com conta real.
Os trechos marcados com "CONFERIR" são os mais prováveis de precisar de ajuste na primeira chamada real.
"""
import hmac
import os
import time

import requests

URL_PADRAO = "https://api.assinafy.com.br/v1"
TIMEOUT = (8, 60)


class ErroAssinatura(Exception):
    """Falha ao falar com a Assinafy; a mensagem já é amigável para o corretor."""


ErroAutentique = ErroAssinatura  # nome usado pelo main.py (mesma interface nos dois provedores)


def _chave() -> str:
    return (os.environ.get("ASSINAFY_API_KEY") or "").strip()


def _conta() -> str:
    return (os.environ.get("ASSINAFY_ACCOUNT_ID") or "").strip()


def _base() -> str:
    return (os.environ.get("ASSINAFY_API_URL") or URL_PADRAO).strip().rstrip("/")


def configurado() -> bool:
    return bool(_chave() and _conta())


def modo_teste() -> bool:
    return _base() != URL_PADRAO


def tamanho_maximo_bytes() -> int:
    try:
        return int(float(os.environ.get("ASSINATURA_MAX_MB", "25")) * 1024 * 1024)
    except ValueError:
        return 25 * 1024 * 1024


def _cab() -> dict:
    return {"X-Api-Key": _chave(), "Accept": "application/json"}


def _msg_erro(resp) -> str:
    try:
        corpo = resp.json()
        m = corpo.get("message") or corpo.get("error") or ""
        return str(m)[:200]
    except Exception:
        return ""


def _chamar(metodo: str, caminho: str, **kw):
    url = f"{_base()}/{caminho.lstrip('/')}"
    try:
        resp = requests.request(metodo, url, headers=_cab(), timeout=kw.pop("timeout", TIMEOUT), **kw)
    except requests.RequestException:
        raise ErroAssinatura("Sem conexão com a Assinafy. Tente de novo em instantes.")
    if resp.status_code in (401, 403):
        raise ErroAssinatura("A Assinafy recusou o acesso. Avise o administrador para conferir a chave da integração.")
    if resp.status_code == 429:
        raise ErroAssinatura("Muitas consultas à Assinafy em pouco tempo. Aguarde um minuto e tente de novo.")
    if resp.status_code >= 500:
        raise ErroAssinatura("A Assinafy está indisponível no momento. Tente de novo em instantes.")
    if resp.status_code >= 400:
        m = _msg_erro(resp)
        raise ErroAssinatura(f"A Assinafy não aceitou o pedido: {m}" if m else "A Assinafy não aceitou o pedido.")
    return resp


def _dados(resp) -> dict:
    """A API responde { status, message, data }; aceita também o objeto direto."""
    try:
        corpo = resp.json()
    except ValueError:
        raise ErroAssinatura("Resposta inesperada da Assinafy.")
    if isinstance(corpo, dict) and isinstance(corpo.get("data"), (dict, list)):
        return corpo["data"]
    return corpo


def _aguardar_documento_pronto(doc_id: str, tentativas: int = 20) -> None:
    """Espera a Assinafy terminar de processar o PDF (CONFERIR os nomes de status na 1ª chamada real)."""
    for _ in range(tentativas):
        d = _dados(_chamar("GET", f"documents/{doc_id}"))
        status = str((d or {}).get("status") or "").lower()
        if status and status not in ("uploading", "uploaded", "metadata_processing", "processing"):
            return
        time.sleep(1.5)


def _achar_assinante_por_email(email: str):
    """Procura, na conta, um assinante já cadastrado com este e-mail (a Assinafy não aceita duplicar)."""
    alvo = (email or "").strip().lower()
    for pagina in (1, 2, 3):
        lista = _dados(_chamar("GET", f"accounts/{_conta()}/signers", params={"search": email, "page": pagina, "per-page": 100}))
        if isinstance(lista, dict):
            lista = lista.get("items") or lista.get("data") or []
        for x in lista or []:
            if isinstance(x, dict) and str(x.get("email") or "").strip().lower() == alvo and x.get("id"):
                return x["id"]
        if not lista or len(lista) < 100:
            break
    return None


def _obter_assinante(nome: str, email: str) -> str:
    """Cadastra o assinante; se o e-mail já existe na conta (outro laudo), reaproveita o cadastro."""
    try:
        r = _dados(_chamar("POST", f"accounts/{_conta()}/signers", json={"full_name": nome, "email": email}))
        sid = (r or {}).get("id")
        if sid:
            return sid
    except ErroAssinatura as e:
        texto = str(e).lower()
        if "existe" not in texto and "exist" not in texto and "already" not in texto:
            raise
    sid = _achar_assinante_por_email(email)
    if not sid:
        raise ErroAssinatura("A Assinafy não cadastrou um dos assinantes.")
    return sid


def criar_documento(nome: str, caminho_pdf: str, signatarios: list) -> dict:
    """
    signatarios: [{"nome","email","presencial"}]. A Assinafy envia o link por e-mail.
    Retorna {"id": ..., "signatures": [{"public_id","email","name","link"}...]} (public_id = id do assinante).
    """
    if any(not s.get("email") for s in signatarios):
        raise ErroAssinatura("A assinatura presencial (só por link) ainda não está disponível na Assinafy. Informe o e-mail de cada pessoa.")

    try:
        with open(caminho_pdf, "rb") as arq:
            resp = _chamar(
                "POST", f"accounts/{_conta()}/documents",
                files={"file": (os.path.basename(caminho_pdf), arq, "application/pdf")}, timeout=(8, 180),
            )
    except OSError:
        raise ErroAssinatura("Não foi possível ler o laudo para enviar.")
    doc = _dados(resp)
    doc_id = (doc or {}).get("id")
    if not doc_id:
        raise ErroAssinatura("A Assinafy não confirmou o recebimento do documento.")

    criados = []
    try:
        _aguardar_documento_pronto(doc_id)
        for s in signatarios:  # CONFERIR: caminho/campos do cadastro de assinante
            sid = _obter_assinante(s["nome"], s["email"])
            if not sid:
                raise ErroAssinatura("A Assinafy não cadastrou um dos assinantes.")
            criados.append({"public_id": sid, "email": s["email"], "name": s["nome"], "link": ""})
        _chamar("POST", f"documents/{doc_id}/assignments", json={
            "method": "virtual",
            "message": f"Laudo de vistoria: {nome}"[:300],
            "signers": [  # CONFERIR: valores de verification_method / notification_methods
                {"id": c["public_id"], "verification_method": "Email", "notification_methods": ["Email"]}
                for c in criados
            ],
        })
    except ErroAssinatura:
        try:
            remover_documento(doc_id)  # não deixa documento órfão na conta
        except ErroAssinatura:
            pass
        raise
    return {"id": doc_id, "signatures": criados}


def _estrutura(obj, nivel=0):
    """Só os NOMES dos campos (sem dados pessoais), para o log ajudar a ajustar a integração."""
    if isinstance(obj, dict):
        return {k: (_estrutura(v, nivel + 1) if nivel < 3 else "...") for k, v in obj.items()}
    if isinstance(obj, list):
        return [_estrutura(obj[0], nivel + 1)] if obj else []
    return type(obj).__name__


def _achar_lista_assinantes(d: dict) -> list:
    """Procura, em alguns lugares prováveis, a lista de assinantes do pedido."""
    assign = d.get("assignment") or {}
    candidatos = [
        assign.get("signers"), (assign.get("summary") or {}).get("signers"), assign.get("signer_assignments"),
        d.get("signers"), d.get("assignments"), (d.get("summary") or {}).get("signers"),
    ]
    for c in candidatos:
        if isinstance(c, list) and c and isinstance(c[0], dict):
            return c
    return []


def consultar_documento(doc_id: str) -> dict:
    """Devolve no mesmo formato do autentique.py: signatures[{public_id, viewed, signed, rejected}] e files.signed."""
    import logging
    d = _dados(_chamar("GET", f"documents/{doc_id}")) or {}
    agora = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    status = str(d.get("status") or "").lower()
    # 'certificating' = todos já assinaram e a Assinafy está gerando o PDF final
    concluido = status in ("certificated", "certificating")
    recusado = status in ("rejected_by_signer", "rejected_by_user")
    logging.getLogger("uvicorn.error").info("Assinafy doc %s status=%s estrutura=%s", doc_id, status, _estrutura(d))
    assign = d.get("assignment") or {}
    resumo = assign.get("summary") or {}
    # Campos confirmados no log real: assignment.signers[].completed e assignment.summary.signers[].completed
    ids_completos = set()
    for lista in (assign.get("signers"), resumo.get("signers")):
        for x in lista or []:
            if isinstance(x, dict) and x.get("completed") is True and x.get("id"):
                ids_completos.add(x["id"])
    logging.getLogger("uvicorn.error").info(
        "Assinafy resumo: %s de %s assinaram; ids_completos=%d is_closed=%s",
        resumo.get("completed_count"), resumo.get("signer_count"), len(ids_completos), d.get("is_closed"))
    sigs = []
    for it in _achar_lista_assinantes(d):
        sub = it.get("signer") if isinstance(it.get("signer"), dict) else {}
        sid = it.get("signer_id") or sub.get("id") or it.get("id")
        st = str(it.get("status") or it.get("state") or "").lower()
        assinou = (concluido or sid in ids_completos or bool(it.get("signed_at")) or bool(it.get("completed")) or bool(it.get("has_signed"))
                   or bool(it.get("completed_at")) or st in ("signed", "completed", "done"))
        rec = (not assinou) and (recusado or bool(it.get("rejected_at")) or "reject" in st or "declin" in st)
        visto = it.get("viewed_at") or it.get("first_viewed_at") or it.get("opened_at")
        sigs.append({
            "public_id": sid,
            "viewed": {"created_at": visto} if visto else None,
            "signed": {"created_at": it.get("signed_at") or it.get("completed_at") or agora} if assinou else None,
            "rejected": {"created_at": it.get("rejected_at") or agora} if rec else None,
        })
    return {
        "id": doc_id,
        "signatures": sigs,
        "files": {"signed": f"assinafy:{doc_id}" if status == "certificated" else None},
        "concluido": concluido,
        "recusado": recusado,
    }


def criar_link(public_id: str) -> str:
    return ""  # a Assinafy envia o link por e-mail; não há link avulso por aqui


def remover_documento(doc_id: str) -> None:
    _chamar("DELETE", f"documents/{doc_id}")


def baixar_arquivo(url: str, destino: str) -> None:
    """Baixa o PDF final com certificado ('certificated') e grava de forma atômica."""
    doc_id = url.split(":", 1)[1] if url.startswith("assinafy:") else url
    tmp = destino + ".tmp"
    try:
        resp = _chamar("GET", f"documents/{doc_id}/download/certificated", stream=True, timeout=(8, 180))
        with open(tmp, "wb") as f:
            for bloco in resp.iter_content(1024 * 256):
                f.write(bloco)
        with open(tmp, "rb") as f:
            if f.read(5) != b"%PDF-":
                raise ErroAssinatura("O arquivo recebido da Assinafy não é um PDF válido.")
        os.replace(tmp, destino)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def assinatura_webhook_valida(corpo_bruto: bytes, cabecalho: str) -> bool:
    """A Assinafy não documenta assinatura do aviso; usa-se uma palavra secreta na URL (?token=).
    O aviso só dispara uma consulta oficial à API, então não é confiado como dado."""
    segredo = (os.environ.get("ASSINAFY_WEBHOOK_TOKEN") or "").strip()
    if not segredo or not cabecalho:
        return False
    return hmac.compare_digest(segredo, cabecalho.strip())
