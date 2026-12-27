# Assinatura eletrônica com a Assinafy

O app envia o laudo em PDF para a Assinafy; cada pessoa recebe um e-mail com o link, assina, e o app baixa o PDF final com certificado.

## Variáveis da Railway (Variables) — nunca no código nem no chat
| Variável | Para quê |
|---|---|
| `ASSINAFY_API_KEY` | chave da API (painel da Assinafy) |
| `ASSINAFY_ACCOUNT_ID` | ID da conta |
| `ASSINAFY_WEBHOOK_TOKEN` | (opcional) palavra secreta do aviso automático |
| `ASSINAFY_API_URL` | (opcional) outra base de API, ex.: de testes. Se for diferente da de produção, o app mostra "modo de teste" |
| `ASSINATURA_MAX_MB` | padrão 25 (limite da Assinafy). Acima disso o app envia uma cópia leve das fotos |
| `ASSINATURA_PROVEDOR` | `assinafy` (padrão) ou `autentique` (continua no código como plano B) |

## Aviso automático (webhook), opcional
Cadastre na Assinafy: `https://SEU-APP.up.railway.app/api/assinatura/webhook?token=SUA_PALAVRA`
(mesma palavra de `ASSINAFY_WEBHOOK_TOKEN`). Sem ele o app consulta sozinho a cada 20 segundos com a tela aberta.

## Limitações atuais
- Assinatura presencial (só por link, sem e-mail) não existe com a Assinafy; a opção some da tela.
- Escrito pela documentação pública, ainda sem teste com conta real. Pontos "CONFERIR" em `backend/assinafy.py`:
  cadastro do assinante, valores de verificação/notificação, nomes de status e onde a API lista o andamento de cada assinante.
