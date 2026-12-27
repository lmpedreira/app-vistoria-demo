"""
models.py
Define as tabelas do banco de dados (ORM SQLAlchemy).

Estrutura:
- Corretor: quem está realizando a vistoria
- Vistoria: um "laudo" de vistoria de um imóvel, ligado a um corretor
- Ambiente: cada cômodo/área vistoriada dentro de uma vistoria
- Foto: fotos anexadas a um ambiente
"""
import os
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime

from database import Base


class Corretor(Base):
    __tablename__ = "corretores"

    id = Column(Integer, primary_key=True, index=True)
    nome = Column(String(150), nullable=False)
    creci = Column(String(30), nullable=False)  # registro profissional do corretor
    telefone = Column(String(30))
    email = Column(String(150), unique=True, nullable=False, index=True)

    # Login: senha nunca é guardada em texto puro — só o hash + o sal usados para gerá-lo.
    senha_hash = Column(String(200), nullable=False)
    senha_salt = Column(String(64), nullable=False)
    administrador = Column(Integer, default=0)  # 1 = administrador (único perfil que pode excluir vistorias)
    ativo = Column(Integer, default=1)  # 1 = pode logar, 0 = acesso revogado (sem precisar apagar o registro)

    vistorias = relationship("Vistoria", back_populates="corretor")


class Vistoria(Base):
    __tablename__ = "vistorias"

    id = Column(Integer, primary_key=True, index=True)
    corretor_id = Column(Integer, ForeignKey("corretores.id"), nullable=False)

    # Controle de andamento: evita que uma vistoria pela metade apareça
    # misturada com as já concluídas no histórico/garantia.
    status = Column(String(20), default="Em andamento")  # "Em andamento" ou "Concluída"

    # Quando for uma vistoria de Saída, aponta para a vistoria de Entrada
    # correspondente do mesmo imóvel/contrato, para efeito de comparação.
    vistoria_entrada_id = Column(Integer, ForeignKey("vistorias.id"), nullable=True)

    # Dados do imóvel
    tipo_vistoria = Column(String(20), nullable=False)  # Entrada ou Saída
    numero_contrato = Column(String(60))  # número do contrato de locação
    endereco = Column(String(250), nullable=False)
    tipo_imovel = Column(String(50))  # Apartamento, Casa, Sala Comercial...
    proprietario = Column(String(150))
    proprietario_cpf = Column(String(20))
    proprietario_rg = Column(String(20))
    inquilino = Column(String(150))
    inquilino_cpf = Column(String(20))
    inquilino_rg = Column(String(20))

    observacoes_gerais = Column(Text)
    data_vistoria = Column(DateTime, default=datetime.utcnow)
    criado_em = Column(DateTime, default=datetime.utcnow)
    # Momento em que o laudo foi finalizado (UTC). Usado nos contadores "hoje" e "no mês".
    concluida_em = Column(DateTime, nullable=True)
    # Última vez que o laudo já finalizado foi reaberto para edição (com senha).
    reaberta_em = Column(DateTime, nullable=True)
    # Quando o corretor deu o laudo como concluído SEM assinatura digital (assinado no papel,
    # por exemplo). Só é preenchido com a senha dele. Depois disso o laudo não muda mais.
    concluida_fora_app_em = Column(DateTime, nullable=True)

    pdf_path = Column(String(300))  # caminho do PDF gerado, para consulta/garantia

    corretor = relationship("Corretor", back_populates="vistorias")
    ambientes = relationship(
        "Ambiente", back_populates="vistoria", cascade="all, delete-orphan"
    )
    documentos = relationship(
        "Documento", back_populates="vistoria", cascade="all, delete-orphan"
    )
    fotos_observacoes = relationship(
        "FotoObservacao", back_populates="vistoria", cascade="all, delete-orphan"
    )
    pedidos_assinatura = relationship(
        "PedidoAssinatura", back_populates="vistoria", cascade="all, delete-orphan",
        order_by="PedidoAssinatura.id",
    )
    vistoria_entrada = relationship("Vistoria", remote_side=[id])

    # Propriedades calculadas: usadas pelos schemas de saída da API para
    # informar SE existe PDF, sem nunca expor o caminho real do
    # arquivo no servidor (isso seria um vazamento de informação interna).
    @property
    def assinatura_status(self):
        """Situação do pedido de assinatura em vigor (ou None se não houver)."""
        for pedido in reversed(self.pedidos_assinatura or []):
            if pedido.status != "Cancelado":
                return pedido.status
        return None

    @property
    def situacao(self) -> str:
        """Etapa do laudo para o corretor: Em andamento -> Aguardando assinatura -> Concluída.
        "status" continua dizendo só se o preenchimento foi finalizado (há PDF)."""
        if self.status != "Concluída":
            return "Em andamento"
        if self.assinatura_status == "Concluído" or self.concluida_fora_app_em:
            return "Concluída"
        return "Aguardando assinatura"

    @property
    def pdf_disponivel(self) -> bool:
        return bool(self.pdf_path and os.path.exists(self.pdf_path))


class Documento(Base):
    """
    Documentos anexados à vistoria: RG/CPF do proprietário e do inquilino,
    contrato de locação, comprovante de residência etc. Servem de garantia
    documental junto com o laudo.
    """
    __tablename__ = "documentos"

    id = Column(Integer, primary_key=True, index=True)
    vistoria_id = Column(Integer, ForeignKey("vistorias.id"), nullable=False)

    tipo_documento = Column(String(60), nullable=False)  # ex: RG Proprietário, CPF Inquilino, Contrato
    caminho_arquivo = Column(String(300), nullable=False)

    vistoria = relationship("Vistoria", back_populates="documentos")


class Ambiente(Base):
    __tablename__ = "ambientes"

    id = Column(Integer, primary_key=True, index=True)
    vistoria_id = Column(Integer, ForeignKey("vistorias.id"), nullable=False)

    nome = Column(String(100), nullable=False)  # ex: Sala, Cozinha, Quarto 1
    estado_conservacao = Column(String(30), nullable=False)  # Ótimo/Bom/Regular/Ruim (estado geral do ambiente)
    pintura_nova = Column(String(3), default="Não")  # "Sim" ou "Não"
    observacoes = Column(Text)
    # Identificador gerado pelo aparelho: evita ambiente duplicado se o envio for repetido (sinal ruim)
    id_cliente = Column(String(40), index=True)

    vistoria = relationship("Vistoria", back_populates="ambientes")
    fotos = relationship(
        "Foto", back_populates="ambiente", cascade="all, delete-orphan"
    )
    itens = relationship(
        "ItemAmbiente", back_populates="ambiente", cascade="all, delete-orphan"
    )


class ItemAmbiente(Base):
    """
    Discrimina cada item específico dentro de um ambiente (porta, janela,
    parede, piso, luminária etc.), cada um com seu próprio estado de
    conservação. Isso deixa o laudo bem mais detalhado do que só um estado
    geral por cômodo.
    """
    __tablename__ = "itens_ambiente"

    id = Column(Integer, primary_key=True, index=True)
    ambiente_id = Column(Integer, ForeignKey("ambientes.id"), nullable=False)

    tipo_item = Column(String(50), nullable=False)  # ex: Porta, Janela, Parede, Piso, Luminária
    estado_conservacao = Column(String(30), nullable=False)
    observacoes = Column(Text)

    ambiente = relationship("Ambiente", back_populates="itens")


class Foto(Base):
    __tablename__ = "fotos"

    id = Column(Integer, primary_key=True, index=True)
    ambiente_id = Column(Integer, ForeignKey("ambientes.id"), nullable=False)
    caminho_arquivo = Column(String(300), nullable=False)
    # Identificador gerado pelo aparelho: evita foto duplicada se o envio for repetido (sinal ruim)
    id_cliente = Column(String(40), index=True)

    ambiente = relationship("Ambiente", back_populates="fotos")


class FotoObservacao(Base):
    """Fotos anexadas às observações gerais da vistoria (não pertencem a um ambiente)."""
    __tablename__ = "fotos_observacoes"

    id = Column(Integer, primary_key=True, index=True)
    vistoria_id = Column(Integer, ForeignKey("vistorias.id"), nullable=False, index=True)
    caminho_arquivo = Column(String(300), nullable=False)

    vistoria = relationship("Vistoria", back_populates="fotos_observacoes")


class PedidoAssinatura(Base):
    """Envio do laudo para assinatura eletrônica na Autentique."""
    __tablename__ = "pedidos_assinatura"

    id = Column(Integer, primary_key=True, index=True)
    vistoria_id = Column(Integer, ForeignKey("vistorias.id"), nullable=False, index=True)
    autentique_id = Column(String(60), nullable=False, index=True)
    status = Column(String(20), nullable=False, default="Aguardando")  # Aguardando, Concluído, Recusado, Cancelado
    teste = Column(Integer, default=0)  # 1 = modo de teste (sem validade jurídica)
    criado_em = Column(DateTime, default=datetime.utcnow)
    concluido_em = Column(DateTime)
    consultado_em = Column(DateTime)
    criado_por_id = Column(Integer, ForeignKey("corretores.id"))
    pdf_assinado_path = Column(String(300))

    vistoria = relationship("Vistoria", back_populates="pedidos_assinatura")
    signatarios = relationship(
        "Signatario", back_populates="pedido", cascade="all, delete-orphan", order_by="Signatario.id"
    )


class Signatario(Base):
    __tablename__ = "signatarios_assinatura"

    id = Column(Integer, primary_key=True, index=True)
    pedido_id = Column(Integer, ForeignKey("pedidos_assinatura.id"), nullable=False, index=True)
    papel = Column(String(20), nullable=False)      # Proprietário, Inquilino, Corretor
    nome = Column(String(150), nullable=False)
    email = Column(String(150))
    public_id = Column(String(60))
    link = Column(String(200))
    visualizado_em = Column(DateTime)
    assinado_em = Column(DateTime)
    recusado_em = Column(DateTime)

    pedido = relationship("PedidoAssinatura", back_populates="signatarios")
