"""
autentique.py
Integração com a Autentique (assinatura eletrônica com validade jurídica) pela API GraphQL v2.

Variáveis de ambiente (definidas na Railway, nunca no código):
  AUTENTIQUE_TOKEN           token da API (painel do desenvolvedor da Autentique)
  AUTENTIQUE_SANDBOX         "0" para valer de verdade; qualquer outro valor (ou vazio) = modo de teste,
                             em que os documentos NÃO têm validade e não gastam créditos
  AUTENTIQUE_WEBHOOK_SECRET  (opcional) segredo para validar os avisos automáticos da Autentique
  ASSINATURA_MAX_MB          tamanho máximo do PDF aceito pelo plano (padrão 20; o plano grátis aceita 5)
"""
import hashlib
import hmac
import json
import os

import requests

URL_API = "https://api.autentique.com.br/v2/graphql"
TIMEOUT = (8, 60)  # conectar, ler (o envio do PDF pode demorar)


class ErroAutentique(Exception):
    """Falha ao falar com a Autentique; a mensagem já é amigável para o corretor."""


def _token() -> str:
    return (os.environ.get("AUTENTIQUE_TOKEN") or "").strip()


def configurado() -> bool:
    return bool(_token())


def modo_teste() -> bool:
    return os.environ.get("AUTENTIQUE_SANDBOX", "1").strip() != "0"


def tamanho_maximo_bytes() -> int:
    try:
        return int(float(os.environ.get("ASSINATURA_MAX_MB", "20")) * 1024 * 1024)
    except ValueError:
        return 20 * 1024 * 1024


def _cabecalho() -> dict:
    return {"Authorization": f"Bearer {_token()}"}


def _tratar_resposta(resp) -> dict:
    if resp.status_code in (401, 403):
        raise ErroAutentique("A Autentique recusou o acesso. Avise o administrador para conferir o token da integração.")
    if resp.status_code == 429:
        raise ErroAutentique("Muitas consultas à Autentique em pouco tempo. Aguarde um minuto e tente de novo.")
    if resp.status_code >= 500:
        raise ErroAutentique("A Autentique está indisponível no momento. Tente de novo em instantes.")
    try:
        corpo = resp.json()
    except ValueError:
        raise ErroAutentique("Resposta inesperada da Autentique.")
    if corpo.get("errors"):
        msg = str(corpo["errors"][0].get("message", "")).strip()
        raise ErroAutentique(f"A Autentique não aceitou o pedido: {msg[:200]}" if msg else "A Autentique não aceitou o pedido.")
    return corpo.get("data") or {}


def _consulta(query: str, variaveis: dict = None) -> dict:
    try:
        resp = requests.post(URL_API, headers=_cabecalho(), json={"query": query, "variables": variaveis or {}}, timeout=TIMEOUT)
    except requests.RequestException:
        raise ErroAutentique("Sem conexão com a Autentique. Tente de novo em instantes.")
    return _tratar_resposta(resp)


def criar_documento(nome: str, caminho_pdf: str, signatarios: list) -> dict:
    """
    signatarios: [{"nome","email","presencial"}]. Com e-mail, a Autentique envia o link;
    sem e-mail (presencial), só devolve o link para abrir na hora.
    Retorna {"id": ..., "signatures": [{"public_id","email","name","link"}...]}.
    """
    assinantes = []
    for s in signatarios:
        item = {"name": s["nome"], "action": "SIGN"}
        if s.get("email"):
            item["email"] = s["email"]
        assinantes.append(item)

    sandbox = "sandbox: true," if modo_teste() else ""
    consulta = (
        "mutation CriarDocumento($document: DocumentInput!, $signers: [SignerInput!]!, $file: Upload!) {"
        f" createDocument({sandbox} document: $document, signers: $signers, file: $file) {{"
        " id name signatures { public_id name email link { short_link } } } }"
    )
    operacoes = {
        "query": consulta,
        "variables": {"document": {"name": nome[:120], "locale": {"country": "BR", "language": "pt-BR", "timezone": "America/Sao_Paulo"}},
                      "signers": assinantes, "file": None},
    }
    try:
        with open(caminho_pdf, "rb") as arq:
            resp = requests.post(
                URL_API, headers=_cabecalho(),
                data={"operations": json.dumps(operacoes), "map": json.dumps({"file": ["variables.file"]})},
                files={"file": (os.path.basename(caminho_pdf), arq, "application/pdf")},
                timeout=TIMEOUT,
            )
    except requests.RequestException:
        raise ErroAutentique("Não foi possível enviar o laudo à Autentique (conexão). Tente de novo.")
    doc = _tratar_resposta(resp).get("createDocument")
    if not doc or not doc.get("id"):
        raise ErroAutentique("A Autentique não confirmou a criação do documento.")
    return {
        "id": doc["id"],
        "signatures": [
            {"public_id": a.get("public_id"), "name": a.get("name"), "email": a.get("email"),
             "link": ((a.get("link") or {}).get("short_link"))}
            for a in (doc.get("signatures") or [])
        ],
    }


def consultar_documento(doc_id: str) -> dict:
    dados = _consulta(
        "query($id: UUID!) { document(id: $id) { id files { original signed }"
        " signatures { public_id name email viewed { created_at } signed { created_at } rejected { created_at } } } }",
        {"id": doc_id},
    )
    doc = dados.get("document")
    if not doc:
        raise ErroAutentique("Documento não encontrado na Autentique.")
    return doc


def criar_link(public_id: str) -> str:
    dados = _consulta(
        "mutation($p: UUID!) { createLinkToSignature(public_id: $p) { short_link } }", {"p": public_id}
    )
    return ((dados.get("createLinkToSignature") or {}).get("short_link")) or ""


def remover_documento(doc_id: str) -> None:
    _consulta("mutation($id: UUID!) { deleteDocument(id: $id) }", {"id": doc_id})


def baixar_arquivo(url: str, destino: str) -> None:
    """Baixa o PDF assinado (primeiro sem credenciais; se negar, com o token) e grava de forma atômica."""
    tmp = destino + ".tmp"
    try:
        for cab in ({}, _cabecalho()):
            with requests.get(url, headers=cab, stream=True, timeout=TIMEOUT) as resp:
                if resp.status_code in (401, 403) and not cab:
                    continue
                if resp.status_code != 200:
                    raise ErroAutentique("Não foi possível baixar o laudo assinado agora.")
                with open(tmp, "wb") as f:
                    for bloco in resp.iter_content(1024 * 256):
                        f.write(bloco)
            break
        with open(tmp, "rb") as f:
            if f.read(5) != b"%PDF-":
                raise ErroAutentique("O arquivo recebido da Autentique não é um PDF válido.")
        os.replace(tmp, destino)
    except requests.RequestException:
        raise ErroAutentique("Não foi possível baixar o laudo assinado agora.")
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def assinatura_webhook_valida(corpo_bruto: bytes, cabecalho: str) -> bool:
    segredo = (os.environ.get("AUTENTIQUE_WEBHOOK_SECRET") or "").strip()
    if not segredo or not cabecalho:
        return False
    esperado = hmac.new(segredo.encode(), corpo_bruto, hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperado, cabecalho.strip().lower())
