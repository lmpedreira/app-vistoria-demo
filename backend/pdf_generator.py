"""
pdf_generator.py
Gera o PDF do laudo de vistoria usando ReportLab, com a identidade visual
da Imobiliária Exemplo (preto e amarelo).

SEGURANÇA: todo texto que vem do usuário (nome, observações, endereço etc.)
passa pela função seguro() antes de entrar num Paragraph/Table. O Paragraph
do ReportLab interpreta uma mini-linguagem de marcação parecida com HTML
(ex: <b>, <i>), então um texto digitado pelo corretor contendo "<" ou "&"
sem tratamento poderia quebrar a geração do PDF ou, em tese, ser interpretado
como marcação indevida. Isso é tratado de forma automática e silenciosa --
não é preciso fazer nada manualmente ao chamar gerar_pdf_vistoria().
"""
import io
import os
from xml.sax.saxutils import escape as _xml_escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    Image,
    PageBreak,
    CondPageBreak,
    KeepTogether,
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER

from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas as _canvas

AMARELO = colors.HexColor("#F5C400")
PRETO = colors.HexColor("#1A1A1A")

import config
from empresa import EMPRESA


# ---------------------------------------------------------------------------
# Fotos otimizadas para o PDF: as fotos originais (até 2200 px) deixavam o laudo
# com dezenas de MB, o que estourava memória/tempo na geração e passava do limite
# de plataformas de assinatura. No PDF elas aparecem com poucos centímetros, então
# reduzimos o lado maior e recomprimimos (a foto original continua guardada intacta).
# ---------------------------------------------------------------------------
LADO_MAX_FOTO_PDF = 1600       # px, fotos dos ambientes e das observações
LADO_MAX_DOC_PDF = 1600        # px, RG/CPF/contrato (precisam continuar legíveis)
QUALIDADE_FOTO_PDF = 80


def _otimizar_imagem(caminho: str, lado_max: int, qualidade: int):
    """Devolve um BytesIO com o JPEG reduzido, ou o próprio caminho se não der para otimizar."""
    try:
        from PIL import Image as _PILImage, ImageOps as _ImageOps
        with _PILImage.open(caminho) as im:
            im.draft("RGB", (lado_max * 2, lado_max * 2))  # decodifica JPEG já em tamanho menor (menos memória)
            im = _ImageOps.exif_transpose(im)
            if im.mode not in ("RGB", "L"):
                fundo = _PILImage.new("RGB", im.size, "white")
                fundo.paste(im.convert("RGBA"), mask=im.convert("RGBA").split()[-1])
                im = fundo
            im.thumbnail((lado_max, lado_max))
            saida = io.BytesIO()
            im.save(saida, "JPEG", quality=qualidade, optimize=True)
            saida.seek(0)
            return saida
    except Exception:
        return caminho


def imagem_pdf(caminho: str, largura, altura, lado_max: int = LADO_MAX_FOTO_PDF, qualidade: int = QUALIDADE_FOTO_PDF):
    return Image(_otimizar_imagem(caminho, lado_max, qualidade), width=largura, height=altura)

REPORTS_DIR = config.REPORTS_DIR
os.makedirs(REPORTS_DIR, exist_ok=True)

LOGO_PATH = os.path.join(os.path.dirname(__file__), "assets", "logo.png")

MESES_PT = [
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
]

EXTENSOES_IMAGEM = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}


import re as _re
import unicodedata as _unicodedata


def _normalizar(texto) -> str:
    sem_acento = _unicodedata.normalize("NFD", str(texto or "")).encode("ascii", "ignore").decode()
    return sem_acento.lower()


# Mesmas regras de ícone do app (frontend/js/icones.js): o nome do ambiente/item escolhe o desenho.
_REGRAS_ICONE_AMBIENTE = [
    ("quarto", r"quarto|suite|dormit"), ("cozinha", r"cozinha|copa"),
    ("banheiro", r"banheiro|lavabo|wc|sanitario"), ("servico", r"servico|lavanderia"),
    ("garagem", r"garagem|vaga"), ("escritorio", r"escritorio|home office|biblioteca"),
    ("externa", r"varanda|sacada|quintal|jardim|area externa|churrasq"),
    ("sala", r"sala|estar|jantar|living|hall"),
]
_REGRAS_ICONE_ITEM = [
    ("macaneta", r"macaneta|fechadura|trinco"), ("porta", r"porta"), ("janela", r"janela|vidro|esquadria"),
    ("parede", r"parede|muro"), ("luminaria", r"lumin|lampada|lustre|iluminacao"),
    ("piso", r"piso|chao|revestimento|azulejo"), ("tomada", r"tomada"), ("interruptor", r"interruptor"),
    ("torneira", r"torneira|registro"), ("sifao", r"sifao|ralo"), ("pia", r"pia|cuba|lavatorio"),
    ("chuveiro", r"chuveiro|ducha"), ("vaso", r"vaso|sanitario|privada"), ("box", r"box"),
    ("ventilador", r"ventilador|ventoinha"), ("teto", r"teto|forro"), ("armario", r"armario|gaveta|guarda"), ("bancada", r"bancada|balcao"),
    ("rodape", r"rodape"),
]


def _icone_pdf(tipo: str, nome, tamanho):
    """Imagem do ícone (PNG em assets/) para o ambiente ('a') ou item ('i'); '' se o arquivo não existir."""
    n = _normalizar(nome)
    regras = _REGRAS_ICONE_AMBIENTE if tipo == "a" else _REGRAS_ICONE_ITEM
    chave = next((k for k, rx in regras if _re.search(rx, n)), "outros" if tipo == "a" else "padrao")
    caminho = os.path.join(ASSETS_DIR, f"ic_{tipo}_{chave}.png")
    if not os.path.exists(caminho):
        return ""
    return Image(caminho, width=tamanho, height=tamanho)


def hora_brasil(dt):
    """O banco guarda a hora em UTC (sem fuso). No laudo, mostra sempre o horário de Brasília."""
    if dt is None:
        return None
    from datetime import timezone as _tz, timedelta as _td
    try:
        from zoneinfo import ZoneInfo
        fuso = ZoneInfo("America/Sao_Paulo")
    except Exception:
        # Servidor sem banco de fusos: o Brasil não tem horário de verão desde 2019, então -3 h fixo dá o mesmo resultado.
        fuso = _tz(_td(hours=-3))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_tz.utc)
    return dt.astimezone(fuso)


def data_por_extenso(data):
    return f"{data.day} de {MESES_PT[data.month - 1]} de {data.year}"


def bruto(valor) -> str:
    """Texto puro para células de Table (que NÃO interpretam marcação, então não devem ser escapadas)."""
    return "" if valor is None else str(valor)


def seguro(valor) -> str:
    """Escapa texto digitado pelo usuário antes de entrar no PDF (ver nota no topo do arquivo)."""
    if valor is None:
        return ""
    return _xml_escape(str(valor))


ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")


def _linhas_rodape():
    """
    Monta as linhas do rodapé a partir de empresa.py (campos vazios somem).
    Cada linha é uma lista de (icone, texto): icone = "whatsapp"/"instagram"/"facebook" ou "".
    """
    e = EMPRESA
    def juntar(*partes):
        return "  |  ".join(p for p in partes if p)
    linhas = []
    l1 = juntar(e.get("razao_social", ""), f"CNPJ {e['cnpj']}" if e.get("cnpj") else "", e.get("creci", ""))
    if l1: linhas.append([("", l1)])
    if e.get("endereco"): linhas.append([("", e["endereco"])])
    l3 = []
    tel, zap = e.get("telefone", ""), e.get("whatsapp", "")
    if tel and tel == zap:
        l3.append(("whatsapp", f"{tel}"))
    else:
        if tel: l3.append(("", f"Tel. {tel}"))
        if zap: l3.append(("whatsapp", zap))
    if e.get("email"): l3.append(("", e["email"]))
    if l3: linhas.append(l3)
    l4 = []
    if e.get("site"): l4.append(("", e["site"]))
    if e.get("instagram"): l4.append(("instagram", e["instagram"]))
    if e.get("facebook"): l4.append(("facebook", e["facebook"]))
    if l4: linhas.append(l4)
    return linhas


def desenhar_rodape(canvas, doc):
    """Rodapé institucional da última página do laudo (os PDFs anexados ficam de fora)."""
    canvas.saveState()
    largura, _ = A4
    esq, dir_ = 1.5 * cm, largura - 1.5 * cm
    canvas.setStrokeColor(AMARELO)
    canvas.setLineWidth(1.4)
    canvas.line(esq, 2.45 * cm, dir_, 2.45 * cm)
    x_texto = esq
    if os.path.exists(LOGO_PATH):
        try:
            lado = 1.3 * cm  # fica inteiro abaixo da linha amarela (2,45 cm)
            canvas.drawImage(LOGO_PATH, esq, 0.95 * cm, width=lado, height=lado, preserveAspectRatio=True, mask="auto")
            x_texto = esq + lado + 0.35 * cm
        except Exception:
            pass
    canvas.setFillColor(colors.HexColor("#55575C"))
    y = 2.0 * cm
    ico = 0.3 * cm
    for i, linha in enumerate(_linhas_rodape()):
        fonte = "Helvetica-Bold" if i == 0 else "Helvetica"
        canvas.setFont(fonte, 7.6)
        x = x_texto
        for j, (icone, texto) in enumerate(linha):
            if j:
                canvas.drawString(x, y, "  |  ")
                x += canvas.stringWidth("  |  ", fonte, 7.6)
            caminho = os.path.join(ASSETS_DIR, f"icone_{icone}.png") if icone else ""
            if caminho and os.path.exists(caminho):
                try:
                    canvas.drawImage(caminho, x, y - 0.06 * cm, width=ico, height=ico, mask="auto")
                    x += ico + 0.12 * cm
                except Exception:
                    pass
            canvas.drawString(x, y, texto)
            x += canvas.stringWidth(texto, fonte, 7.6)
        y -= 0.36 * cm
    canvas.restoreState()


def carimbar_rodape_ultima_pagina(caminho_pdf: str) -> None:
    """Desenha o rodapé institucional só na última página do laudo (a das assinaturas)."""
    leitor = PdfReader(caminho_pdf)
    escritor = PdfWriter()
    ultima = len(leitor.pages) - 1
    for i, pagina in enumerate(leitor.pages):
        if i == ultima:
            buffer = io.BytesIO()
            c = _canvas.Canvas(buffer, pagesize=(float(pagina.mediabox.width), float(pagina.mediabox.height)))
            desenhar_rodape(c, None)
            c.save()
            buffer.seek(0)
            pagina.merge_page(PdfReader(buffer).pages[0])
        escritor.add_page(pagina)
    tmp = caminho_pdf + ".rod.tmp"
    with open(tmp, "wb") as f:
        escritor.write(f)
    os.replace(tmp, caminho_pdf)


def numerar_paginas(caminho_pdf: str) -> None:
    """
    Carimba "Página X de Y" no rodapé de TODAS as páginas do PDF final,
    inclusive as dos documentos em PDF anexados (contrato escaneado etc.),
    para que a numeração seja contínua e o total reflita o arquivo inteiro.
    """
    leitor = PdfReader(caminho_pdf)
    total = len(leitor.pages)
    escritor = PdfWriter()
    for numero, pagina in enumerate(leitor.pages, start=1):
        largura = float(pagina.mediabox.width)
        altura = float(pagina.mediabox.height)
        buffer = io.BytesIO()
        c = _canvas.Canvas(buffer, pagesize=(largura, altura))
        texto = f"Página {numero} de {total}"
        c.setFont("Helvetica", 8.5)
        largura_texto = c.stringWidth(texto, "Helvetica", 8.5)
        x, y = (largura - largura_texto) / 2, 0.45 * cm
        # Faixa branca atrás do número, para ficar legível mesmo sobre documentos escaneados.
        c.setFillColor(colors.white)
        c.rect(x - 6, y - 3, largura_texto + 12, 13, stroke=0, fill=1)
        c.setFillColor(colors.HexColor("#55575C"))
        c.drawString(x, y, texto)
        c.save()
        buffer.seek(0)
        pagina.merge_page(PdfReader(buffer).pages[0])
        escritor.add_page(pagina)

    caminho_tmp = caminho_pdf + ".num.tmp"
    with open(caminho_tmp, "wb") as saida:
        escritor.write(saida)
    os.replace(caminho_tmp, caminho_pdf)


def gerar_pdf_vistoria(vistoria, leve: bool = False) -> str:
    """
    Recebe um objeto Vistoria (SQLAlchemy, já com corretor, ambientes,
    documentos e vistoria_entrada carregados) e gera um PDF do laudo.
    Retorna o caminho do arquivo final gerado.

    leve=True gera uma cópia com fotos mais comprimidas (arquivo vistoria_<id>_leve.pdf),
    usada só para planos de assinatura com limite de tamanho menor. O laudo completo não muda.
    """
    # (lado máx. px, qualidade JPEG) das fotos e dos documentos de identidade
    lado_foto, qual_foto = (800, 58) if leve else (LADO_MAX_FOTO_PDF, QUALIDADE_FOTO_PDF)
    lado_doc, qual_doc = (1100, 68) if leve else (LADO_MAX_DOC_PDF, 80)
    filename = f"vistoria_{vistoria.id}_leve.pdf" if leve else f"vistoria_{vistoria.id}.pdf"
    filepath_final = os.path.join(REPORTS_DIR, filename)

    # Documentos em PDF (ex: contrato de locação escaneado em PDF) não dá pra
    # "colar" como imagem — eles são mesclados como páginas extras no final,
    # depois que o relatório principal é montado. Os em imagem (RG, CPF
    # fotografados etc.) entram incorporados direto no corpo do laudo.
    documentos_pdf = [d for d in (vistoria.documentos or []) if os.path.splitext(d.caminho_arquivo)[1].lower() == ".pdf"]
    documentos_imagem = [d for d in (vistoria.documentos or []) if os.path.splitext(d.caminho_arquivo)[1].lower() in EXTENSOES_IMAGEM]

    # Se vai precisar mesclar PDFs extras, gera o relatório principal num
    # arquivo temporário primeiro; senão, gera direto no destino final.
    filepath_relatorio = filepath_final + ".tmp" if documentos_pdf else filepath_final

    doc = SimpleDocTemplate(
        filepath_relatorio,
        pagesize=A4,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TituloVN", parent=styles["Title"], textColor=PRETO, fontSize=20,
        alignment=TA_CENTER, spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "SubtituloVN", parent=styles["Normal"], textColor=colors.HexColor("#555555"),
        fontSize=11, alignment=TA_CENTER, spaceAfter=16,
    )
    heading_style = ParagraphStyle(
        "HeadingVN", parent=styles["Heading2"], textColor=colors.white, backColor=PRETO,
        fontSize=13, spaceBefore=10, spaceAfter=8, leftIndent=6, borderPadding=6,
    )
    normal_style = styles["Normal"]

    story = []

    # Cabeçalho estilo "papel timbrado": logotipo à esquerda, título centralizado
    title_style_left = ParagraphStyle(
        "TituloVNEsq", parent=styles["Title"], textColor=PRETO, fontSize=18,
        alignment=TA_CENTER, spaceAfter=2,
    )
    subtitle_style_left = ParagraphStyle(
        "SubtituloVNEsq", parent=styles["Normal"], textColor=colors.HexColor("#555555"),
        fontSize=10, alignment=TA_CENTER,
    )

    if os.path.exists(LOGO_PATH):
        # Mantém a proporção do logo dentro de um quadrado de 2,4 cm (evita deformar).
        from reportlab.lib.utils import ImageReader
        larg_px, alt_px = ImageReader(LOGO_PATH).getSize()
        escala = min(2.4 * cm / larg_px, 2.4 * cm / alt_px)
        logo_img = Image(LOGO_PATH, width=larg_px * escala, height=alt_px * escala)
        titulo_cell = [
            Paragraph("IMOBILIÁRIA EXEMPLO", title_style_left),
            Paragraph("Laudo de Vistoria Imobiliária", subtitle_style_left),
        ]
        header_table = Table([[logo_img, titulo_cell]], colWidths=[3 * cm, 14 * cm])
        header_table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN", (0, 0), (0, 0), "CENTER"),
        ]))
        story.append(header_table)
        story.append(Spacer(1, 10))
    else:
        story.append(Paragraph("IMOBILIÁRIA EXEMPLO", title_style))
        story.append(Paragraph("Laudo de Vistoria Imobiliária", subtitle_style))

    bar = Table([[""]], colWidths=[17 * cm], rowHeights=[0.25 * cm])
    bar.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), AMARELO)]))
    story.append(bar)
    story.append(Spacer(1, 16))

    # Dados gerais
    story.append(Paragraph("DADOS DA VISTORIA", heading_style))
    dados_tabela = [
        ["Tipo de vistoria:", bruto(vistoria.tipo_vistoria)],
        ["Nº do contrato:", bruto(vistoria.numero_contrato) or "-"],
        ["Data:", hora_brasil(vistoria.data_vistoria).strftime("%d/%m/%Y %H:%M")],
        ["Endereço do imóvel:", bruto(vistoria.endereco)],
        ["Tipo do imóvel:", bruto(vistoria.tipo_imovel) or "-"],
        ["Proprietário:", bruto(vistoria.proprietario) or "-"],
        ["CPF/RG do proprietário:", bruto(" / ".join(filter(None, [vistoria.proprietario_cpf, vistoria.proprietario_rg]))) or "-"],
        ["Inquilino:", bruto(vistoria.inquilino) or "-"],
        ["CPF/RG do inquilino:", bruto(" / ".join(filter(None, [vistoria.inquilino_cpf, vistoria.inquilino_rg]))) or "-"],
    ]
    t = Table(dados_tabela, colWidths=[5 * cm, 12 * cm])
    t.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story.append(t)
    story.append(Spacer(1, 6))

    # Vínculo com a vistoria de Entrada (quando esta for uma vistoria de Saída)
    entrada_vinculada = getattr(vistoria, "vistoria_entrada", None)
    if vistoria.tipo_vistoria == "Saída" and entrada_vinculada:
        aviso_vinculo = ParagraphStyle(
            "AvisoVinculo", parent=normal_style, fontSize=9.5,
            textColor=colors.HexColor("#1A1A1A"), backColor=colors.HexColor("#FFF6D9"),
            borderPadding=8, spaceAfter=10,
        )
        story.append(Paragraph(
            f"<b>Vistoria de entrada vinculada:</b> laudo nº {entrada_vinculada.id}, "
            f"realizado em {hora_brasil(entrada_vinculada.data_vistoria).strftime('%d/%m/%Y')}"
            + (f", contrato {seguro(entrada_vinculada.numero_contrato)}" if entrada_vinculada.numero_contrato else "")
            + ". Este laudo de saída deve ser comparado ao laudo de entrada acima referenciado.",
            aviso_vinculo,
        ))

    # Corretor responsável
    story.append(Paragraph("CORRETOR RESPONSÁVEL", heading_style))
    corretor_tabela = [
        ["Nome:", bruto(vistoria.corretor.nome)],
        ["CRECI:", bruto(vistoria.corretor.creci)],
        ["Telefone:", bruto(vistoria.corretor.telefone) or "-"],
        ["E-mail:", bruto(vistoria.corretor.email) or "-"],
    ]
    tc = Table(corretor_tabela, colWidths=[5 * cm, 12 * cm])
    tc.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(tc)
    story.append(Spacer(1, 6))

    # Texto padrão do laudo: varia conforme o tipo de vistoria
    texto_justificado = ParagraphStyle(
        "TextoJustificado", parent=normal_style, alignment=4, fontSize=9.5, leading=13, spaceAfter=8,
    )
    if vistoria.tipo_vistoria == "Entrada":
        story.append(Paragraph("LAUDO DE VISTORIA DE ENTRADA", heading_style))
        story.append(Paragraph(
            "O presente Laudo de Vistoria de Entrada é parte integrante do Contrato de "
            "Locação e tem por finalidade registrar, por meio de descrições, observações "
            "e fotografias, as condições de conservação e o estado geral do imóvel no "
            "início da locação.", texto_justificado,
        ))
        story.append(Paragraph(
            "Este documento servirá como referência para a Vistoria de Saída, permitindo "
            "a comparação das condições do imóvel no momento de sua devolução.", texto_justificado,
        ))
        story.append(Spacer(1, 6))
    else:
        story.append(Paragraph("LAUDO DE VISTORIA DE SAÍDA", heading_style))
        story.append(Paragraph(
            "O presente Laudo de Vistoria de Saída é parte integrante do Contrato de "
            "Locação e tem por finalidade registrar, por meio de descrições, observações "
            "e fotografias, as condições de conservação e o estado geral do imóvel no "
            "momento de sua devolução pelo LOCATÁRIO.", texto_justificado,
        ))
        story.append(Paragraph(
            "Este documento será comparado ao Laudo de Vistoria de Entrada, de modo a "
            "apurar eventuais avarias, danos, alterações, faltas de itens ou desgastes não "
            "compatíveis com o uso normal do imóvel, ressalvada a depreciação natural "
            "decorrente do tempo e do uso regular, nos termos do Contrato de Locação e da "
            "legislação aplicável (Lei nº 8.245/1991 — Lei do Inquilinato).", texto_justificado,
        ))
        story.append(Spacer(1, 6))

    fotos_obs = list(getattr(vistoria, "fotos_observacoes", None) or [])
    if vistoria.observacoes_gerais or fotos_obs:
        story.append(Paragraph("Observações gerais:", styles["Heading4"]))
        if vistoria.observacoes_gerais:
            story.append(Paragraph(seguro(vistoria.observacoes_gerais), normal_style))
        imgs_obs = []
        for foto in fotos_obs:
            try:
                if os.path.exists(foto.caminho_arquivo):
                    imgs_obs.append(imagem_pdf(foto.caminho_arquivo, 5 * cm, 3.75 * cm, lado_foto, qual_foto))
            except Exception:
                continue
        story.append(Spacer(1, 4))
        for i in range(0, len(imgs_obs), 3):
            linha = imgs_obs[i:i + 3]
            while len(linha) < 3:
                linha.append("")
            story.append(Table([linha], colWidths=[5.6 * cm] * 3))
            story.append(Spacer(1, 4))
        story.append(Spacer(1, 6))

    if getattr(vistoria, "reaberta_em", None):
        story.append(Paragraph(
            f"Laudo revisado/editado após a conclusão, em {hora_brasil(vistoria.reaberta_em).strftime('%d/%m/%Y %H:%M')}.",
            ParagraphStyle("NotaRevisao", parent=normal_style, fontSize=8.5, textColor=colors.HexColor("#555555")),
        ))
        story.append(Spacer(1, 6))

    # Documentos anexados (RG/CPF, contrato etc.)
    if vistoria.documentos:
        story.append(Paragraph("DOCUMENTOS ANEXADOS", heading_style))

        if documentos_pdf:
            story.append(Paragraph(
                "Os documentos em PDF listados abaixo estão anexados como páginas extras "
                "ao final deste laudo.", ParagraphStyle("NotaPdf", parent=normal_style, fontSize=8.5, spaceAfter=6, textColor=colors.HexColor("#555555")),
            ))

        linhas_docs = [[bruto(d.tipo_documento), "PDF (anexado ao final)" if d in documentos_pdf else "Imagem (abaixo)"] for d in vistoria.documentos]
        tabela_docs = Table([["Tipo", "Formato"]] + linhas_docs, colWidths=[9 * cm, 8 * cm])
        tabela_docs.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2A2A2A")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#DAD8D0")),
        ]))
        story.append(tabela_docs)
        story.append(Spacer(1, 8))

        # Documentos que são imagem (RG/CPF fotografados) entram incorporados aqui mesmo
        if documentos_imagem:
            imgs_doc = []
            for d in documentos_imagem:
                try:
                    if os.path.exists(d.caminho_arquivo):
                        legenda = Paragraph(seguro(d.tipo_documento), ParagraphStyle("LegendaDoc", parent=normal_style, fontSize=8, alignment=TA_CENTER))
                        imgs_doc.append([imagem_pdf(d.caminho_arquivo, 5 * cm, 3.5 * cm, lado_doc, qual_doc), legenda])
                except Exception:
                    continue
            for img, legenda in imgs_doc:
                bloco = Table([[img], [legenda]], colWidths=[5.6 * cm])
                story.append(bloco)
                story.append(Spacer(1, 6))

        story.append(Spacer(1, 4))

    # Ambientes vistoriados
    story.append(CondPageBreak(330))  # "Ambientes" começa na mesma página se ainda houver espaço útil  # quebra só se a página atual já tem conteúdo (evita página em branco)
    story.append(Paragraph("AMBIENTES VISTORIADOS", heading_style))
    story.append(Spacer(1, 6))

    if not vistoria.ambientes:
        story.append(Paragraph("Nenhum ambiente cadastrado.", normal_style))

    for ambiente in vistoria.ambientes:
        story.append(CondPageBreak(6 * cm))  # não deixa o título do ambiente sozinho no fim da página
        amb_header = Table(
            [[_icone_pdf("a", ambiente.nome, 0.62 * cm), f"{bruto(ambiente.nome)}  —  Estado: {bruto(ambiente.estado_conservacao)}"]],
            colWidths=[1.1 * cm, 15.9 * cm],
        )
        amb_header.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), AMARELO),
            ("TEXTCOLOR", (0, 0), (-1, -1), PRETO),
            ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 11),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (0, 0), 8),
            ("RIGHTPADDING", (0, 0), (0, 0), 0),
            ("LEFTPADDING", (1, 0), (1, 0), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(amb_header)
        story.append(Spacer(1, 4))

        pintura_sim = (getattr(ambiente, "pintura_nova", "Não") or "Não") == "Sim"
        selo_pintura = Table([[f"Pintura nova: {'SIM' if pintura_sim else 'NÃO'}"]], colWidths=[17 * cm])  # mesma largura do cabeçalho do ambiente
        selo_pintura.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#2E7D32") if pintura_sim else colors.HexColor("#B3261E")),
            ("TEXTCOLOR", (0, 0), (-1, -1), colors.white),
            ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ]))
        story.append(selo_pintura)
        story.append(Spacer(1, 6))

        if ambiente.observacoes:
            story.append(Paragraph(f"Observações: {seguro(ambiente.observacoes)}", normal_style))
            story.append(Spacer(1, 4))

        if ambiente.itens:
            linhas_itens = [["Item", "", "Estado", "Observações"]]
            estilo_celula = ParagraphStyle("CelulaItem", parent=normal_style, fontSize=9.5, leading=11.5, spaceAfter=0)
            for item in ambiente.itens:
                # Paragraph quebra a linha: observações longas não ultrapassam a margem da página
                linhas_itens.append([
                    _icone_pdf("i", item.tipo_item, 0.5 * cm),
                    bruto(item.tipo_item),
                    bruto(item.estado_conservacao),
                    Paragraph(seguro(item.observacoes).replace("\n", "<br/>") if item.observacoes else "-", estilo_celula),
                ])

            tabela_itens = Table(linhas_itens, colWidths=[0.9 * cm, 3.4 * cm, 2.8 * cm, 9.9 * cm])
            estilo_itens = [
                ("SPAN", (0, 0), (1, 0)),
                ("LEFTPADDING", (0, 1), (0, -1), 6),
                ("RIGHTPADDING", (0, 1), (0, -1), 0),
                ("VALIGN", (0, 1), (0, -1), "MIDDLE"),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2A2A2A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#DAD8D0")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
            cores_estado_pdf = {
                "Ótimo": colors.HexColor("#2E7D32"),
                "Bom": colors.HexColor("#4C8F4A"),
                "Regular": colors.HexColor("#B25E00"),
                "Ruim": colors.HexColor("#B3261E"),
            }
            for i, item in enumerate(ambiente.itens, start=1):
                cor = cores_estado_pdf.get(item.estado_conservacao)
                if cor:
                    estilo_itens.append(("TEXTCOLOR", (2, i), (2, i), cor))
                    estilo_itens.append(("FONTNAME", (2, i), (2, i), "Helvetica-Bold"))
            tabela_itens.setStyle(TableStyle(estilo_itens))
            story.append(tabela_itens)
            story.append(Spacer(1, 6))

        if ambiente.fotos:
            imgs = []
            for foto in ambiente.fotos:
                try:
                    if os.path.exists(foto.caminho_arquivo):
                        imgs.append(imagem_pdf(foto.caminho_arquivo, 5 * cm, 3.75 * cm, lado_foto, qual_foto))
                except Exception:
                    continue
            linhas = [imgs[i:i + 3] for i in range(0, len(imgs), 3)]
            for linha in linhas:
                while len(linha) < 3:
                    linha.append("")
                tabela_fotos = Table([linha], colWidths=[5.6 * cm] * 3)
                story.append(tabela_fotos)
                story.append(Spacer(1, 4))

        story.append(Spacer(1, 10))

    # Disposições finais, ciência e aceite
    story.append(CondPageBreak(330))  # "Disposições finais" começa na mesma página se ainda houver espaço útil

    texto_justificado_2 = ParagraphStyle(
        "TextoJustificado2", parent=normal_style, alignment=4, fontSize=9, leading=12.5, spaceAfter=7,
    )
    subtitulo_numerado = ParagraphStyle(
        "SubtituloNumerado", parent=normal_style, fontSize=10, fontName="Helvetica-Bold", spaceBefore=8, spaceAfter=4,
    )
    bullet_style = ParagraphStyle(
        "BulletStyle", parent=texto_justificado_2, leftIndent=14, bulletIndent=2,
    )

    story.append(Paragraph("DISPOSIÇÕES FINAIS, CIÊNCIA E ACEITE", heading_style))
    story.append(Spacer(1, 6))

    if vistoria.tipo_vistoria == "Entrada":
        story.append(Paragraph("1. CONFERÊNCIA E CONTESTAÇÃO DO LAUDO", subtitulo_numerado))
        story.append(Paragraph(
            "O LOCATÁRIO declara ter recebido acesso ao presente Laudo de Vistoria de "
            "Entrada, incluindo suas descrições, observações e registros fotográficos.", texto_justificado_2,
        ))
        story.append(Paragraph(
            "Caso identifique alguma divergência, avaria ou condição preexistente que não "
            "esteja devidamente registrada, deverá comunicar a ADMINISTRADORA por escrito, "
            "no prazo de até 5 (cinco) dias corridos contados do recebimento das chaves, "
            "indicando o item questionado e, sempre que possível, apresentando fotografias "
            "comprobatórias.", texto_justificado_2,
        ))
        story.append(Paragraph(
            "Decorrido esse prazo sem manifestação, o laudo será considerado aceito como "
            "registro das condições do imóvel no início da locação.", texto_justificado_2,
        ))

        story.append(Paragraph("2. PINTURA NOVA", subtitulo_numerado))
        story.append(Paragraph(
            "Quando estiver assinalada a opção \"SIM\" no campo PINTURA NOVA deste laudo, "
            "fica registrado que o imóvel foi entregue ao LOCATÁRIO com pintura nova.", texto_justificado_2,
        ))
        story.append(Paragraph(
            "Nessa condição, o LOCATÁRIO compromete-se, ao término da locação, a devolver o "
            "imóvel com pintura nova, nas mesmas condições em que o recebeu, conforme "
            "estabelecido no Contrato de Locação.", texto_justificado_2,
        ))
        story.append(Paragraph(
            "O LOCATÁRIO declara estar ciente de que essa condição e a respectiva obrigação "
            "de devolução foram informadas e explicadas pelo corretor responsável durante a "
            "vistoria inicial, sendo sua ciência e concordância formalizadas por meio do "
            "aceite deste Laudo de Vistoria.", texto_justificado_2,
        ))

        story.append(Paragraph("3. VISTORIA DE SAÍDA", subtitulo_numerado))
        story.append(Paragraph(
            "Ao término da locação será realizada a Vistoria de Saída, utilizando o presente "
            "Laudo de Vistoria de Entrada, suas fotografias, descrições e observações como "
            "referência para comparação das condições em que o imóvel foi recebido e "
            "devolvido.", texto_justificado_2,
        ))
        story.append(Paragraph(
            "Na comparação serão verificadas eventuais avarias, danos, alterações ou itens "
            "faltantes ocorridos durante o período da locação, ressalvadas as deteriorações "
            "decorrentes do uso normal do imóvel e do desgaste natural pelo tempo, observadas "
            "as responsabilidades previstas no Contrato de Locação.", texto_justificado_2,
        ))

        story.append(Paragraph("4. CIÊNCIA E ACEITE", subtitulo_numerado))
        story.append(Paragraph("Ao realizar o aceite eletrônico deste laudo, o LOCATÁRIO declara que:", texto_justificado_2))
        for texto_item in [
            "teve acesso ao conteúdo completo do Laudo de Vistoria de Entrada e aos respectivos registros fotográficos;",
            "está ciente do prazo estabelecido para comunicar eventuais divergências;",
            "está ciente das condições registradas quanto à pintura do imóvel, quando aplicável;",
            "reconhece que o presente laudo será utilizado como referência para a Vistoria de Saída; e",
            "declara ciência e concordância com as condições e registros constantes neste documento.",
        ]:
            story.append(Paragraph(f"•&nbsp;&nbsp;{texto_item}", bullet_style))

        story.append(Spacer(1, 4))
        story.append(Paragraph(
            "O aceite eletrônico do presente laudo formaliza a ciência do LOCATÁRIO quanto ao "
            "seu conteúdo e às condições do imóvel registradas no início da locação.", texto_justificado_2,
        ))

    else:
        story.append(Paragraph("1. COMPARAÇÃO COM A VISTORIA DE ENTRADA", subtitulo_numerado))
        story.append(Paragraph(
            "O presente Laudo de Vistoria de Saída é comparado ao Laudo de Vistoria de "
            "Entrada previamente firmado entre as partes, servindo este como parâmetro "
            "objetivo para apuração de eventuais danos, avarias, faltas de itens ou "
            "alterações ocorridas durante o período de locação.", texto_justificado_2,
        ))

        story.append(Paragraph("2. RESPONSABILIDADE DO LOCATÁRIO", subtitulo_numerado))
        story.append(Paragraph(
            "O LOCATÁRIO é responsável pela reparação ou indenização de quaisquer danos, "
            "avarias, faltas de itens, peças, acessórios ou benfeitorias constatados nesta "
            "vistoria que não decorram do uso normal do imóvel e do desgaste natural pelo "
            "tempo, nos termos do art. 23 da Lei nº 8.245/1991 (Lei do Inquilinato) e do "
            "Contrato de Locação firmado entre as partes.", texto_justificado_2,
        ))
        story.append(Paragraph(
            "Inclui-se nessa responsabilidade, de forma não exaustiva: danos em pisos, "
            "paredes, portas, janelas, luminárias e instalações hidráulicas e elétricas, "
            "estado da pintura (quando aplicável a obrigação de devolução com pintura nova, "
            "conforme registrado no Laudo de Vistoria de Entrada), bem como a ausência de "
            "chaves, controles, manuais ou quaisquer itens entregues no ato da locação.", texto_justificado_2,
        ))

        story.append(Paragraph("3. PINTURA NOVA", subtitulo_numerado))
        story.append(Paragraph(
            "Caso o Laudo de Vistoria de Entrada tenha registrado a entrega do imóvel com "
            "pintura nova, verifica-se nesta vistoria de saída se tal condição foi "
            "devidamente restituída pelo LOCATÁRIO, observando-se se a pintura encontra-se "
            "em estado compatível com nova ou se há necessidade de reparo às custas do "
            "LOCATÁRIO, nos termos pactuados no Contrato de Locação.", texto_justificado_2,
        ))

        story.append(Paragraph("4. PRAZO PARA REGULARIZAÇÃO DE PENDÊNCIAS", subtitulo_numerado))
        story.append(Paragraph(
            "Caso sejam identificados danos, avarias ou pendências na presente vistoria, a "
            "ADMINISTRADORA/IMOBILIÁRIA poderá conceder ao LOCATÁRIO prazo para "
            "regularização, reparo ou indenização, sob pena de retenção, total ou parcial, "
            "de valores de caução, depósito, fiança ou qualquer garantia locatícia prevista "
            "no Contrato de Locação, sem prejuízo de outras medidas cabíveis em direito.", texto_justificado_2,
        ))

        story.append(Paragraph("5. RESSALVA QUANTO AO DESGASTE NATURAL", subtitulo_numerado))
        story.append(Paragraph(
            "Não serão imputados ao LOCATÁRIO os desgastes decorrentes do uso normal e "
            "regular do imóvel, nem as deteriorações naturais pelo decurso do tempo, nos "
            "termos do art. 23, inciso III, da Lei nº 8.245/1991.", texto_justificado_2,
        ))

        story.append(Paragraph("6. ISENÇÃO DE RESPONSABILIDADE DA ADMINISTRADORA/IMOBILIÁRIA", subtitulo_numerado))
        story.append(Paragraph(
            "A ADMINISTRADORA e a imobiliária atuam exclusivamente como intermediárias e "
            "gestoras da locação, não se responsabilizando por danos, avarias, prejuízos ou "
            "condutas de responsabilidade exclusiva do LOCATÁRIO ou do PROPRIETÁRIO, "
            "limitando-se ao registro fiel das condições do imóvel constatadas nesta "
            "vistoria.", texto_justificado_2,
        ))

        story.append(Paragraph("7. CIÊNCIA E ACEITE", subtitulo_numerado))
        story.append(Paragraph("Ao realizar o aceite eletrônico deste laudo, o LOCATÁRIO declara que:", texto_justificado_2))
        for texto_item in [
            "teve acesso ao conteúdo completo do presente Laudo de Vistoria de Saída e aos respectivos registros fotográficos;",
            "está ciente das divergências, avarias ou pendências eventualmente apontadas em relação ao Laudo de Vistoria de Entrada;",
            "reconhece sua responsabilidade pelos itens listados que não decorram do uso normal e do desgaste natural do imóvel;",
            "está ciente de que o não ressarcimento ou reparo das pendências poderá ensejar retenção de valores de garantia locatícia e/ou cobrança judicial ou extrajudicial; e",
            "declara ciência e concordância com as condições e registros constantes neste documento, encerrando, para todos os efeitos, a vistoria final do imóvel objeto do Contrato de Locação.",
        ]:
            story.append(Paragraph(f"•&nbsp;&nbsp;{texto_item}", bullet_style))

    # A assinatura é feita por plataforma de assinatura eletrônica (Autentique, pelo app): aqui ficam apenas as
    # linhas em branco (mantidas juntas na mesma página, sem quebrar no meio).
    def celula_assinatura(legenda):
        return [
            Spacer(1, 22),
            Paragraph("_" * 35, ParagraphStyle("linha", parent=normal_style, alignment=TA_CENTER)),
            Spacer(1, 4),
            Paragraph(legenda, ParagraphStyle("legenda", parent=normal_style, alignment=TA_CENTER, fontSize=9)),
        ]

    assinaturas = Table(
        [[celula_assinatura("Corretor Responsável"), celula_assinatura("Proprietário / Inquilino")]],
        colWidths=[8.5 * cm, 8.5 * cm],
    )
    assinaturas.setStyle(TableStyle([
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
    ]))
    story.append(KeepTogether([
        Spacer(1, 6),
        Paragraph(
            f"Cidade Exemplo, {data_por_extenso(hora_brasil(vistoria.data_vistoria))}.",
            ParagraphStyle("CidadeData", parent=normal_style, fontSize=10, spaceAfter=10),
        ),
        Paragraph("ASSINATURAS", heading_style),
        Spacer(1, 6),
        Paragraph(
            "Este laudo é assinado eletronicamente. As assinaturas de cada pessoa, com data, hora e endereço de rede, "
            "constam no certificado de assinatura, nas últimas páginas do documento assinado.",
            ParagraphStyle("AvisoAlude", parent=normal_style, fontSize=9.5, alignment=TA_CENTER),
        ),
        assinaturas,
    ]))
    story.append(CondPageBreak(1.2 * cm))  # reserva a faixa do rodapé na última página
    story.append(Spacer(1, 1.2 * cm))

    doc.build(story)
    carimbar_rodape_ultima_pagina(filepath_relatorio)

    # Mescla os documentos em PDF (contrato escaneado etc.) como páginas extras ao final
    if documentos_pdf:
        writer = PdfWriter()
        for pagina in PdfReader(filepath_relatorio).pages:
            writer.add_page(pagina)
        for documento in documentos_pdf:
            try:
                for pagina in PdfReader(documento.caminho_arquivo).pages:
                    writer.add_page(pagina)
            except Exception:
                continue  # um PDF corrompido/inválido não derruba a geração do laudo inteiro
        with open(filepath_final, "wb") as saida:
            writer.write(saida)
        os.remove(filepath_relatorio)

    numerar_paginas(filepath_final)
    return filepath_final
