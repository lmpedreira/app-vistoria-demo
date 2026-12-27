# App de Vistoria Imobiliária (demonstração)

Aplicação web para corretores fazerem vistorias de imóveis (entrada e saída) pelo celular ou computador, com fotos por ambiente, laudo em PDF e assinatura eletrônica.

> Versão de demonstração: nome, endereço, contatos e logotipo são fictícios, e não há dados reais de clientes.

## Telas

<img src="docs/tela-login.png" alt="Tela de login" width="260"> <img src="docs/tela-inicial.png" alt="Tela inicial" width="260">

## Funcionalidades

- Login com senha (guardada como hash) e token JWT
- Perfis de corretor e administrador
- Vistoria em 3 passos, com salvamento automático
- Fila de fotos para quando o sinal cai
- Geração do laudo em PDF
- Envio para assinatura eletrônica pela API da Assinafy
- Instalável no celular (PWA)

## Tecnologias

- **Backend:** Python, FastAPI, SQLAlchemy, SQLite
- **PDF:** ReportLab e pypdf
- **Frontend:** HTML, CSS e JavaScript
- **Testes:** pytest e Playwright, com GitHub Actions
- **Hospedagem:** Railway, com volume persistente

## Como rodar (Windows)

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python criar_corretor.py
python -m uvicorn main:app --reload
```

Abra `http://localhost:8000`.

As variáveis de ambiente estão em `.env.example`. A assinatura eletrônica precisa de uma conta na Assinafy (veja `ASSINATURA_ASSINAFY.md`).

## Testes

```bash
pip install -r requirements-dev.txt
python -m playwright install chromium
python -m pytest
```
