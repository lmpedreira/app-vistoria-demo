"""
schemas.py
Schemas Pydantic: definem o formato dos dados que entram e saem da API.

Importante (segurança): os schemas de saída (Out) nunca expõem o caminho
real do arquivo no servidor (isso vazaria a estrutura de pastas internas) e
nunca expõem a senha/hash do corretor. Fotos, documentos e o PDF são sempre
acessados por id, através de uma rota protegida que exige login.
"""
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime


class FotoOut(BaseModel):
    id: int

    class Config:
        from_attributes = True


class ItemAmbienteIn(BaseModel):
    tipo_item: str
    estado_conservacao: str
    observacoes: Optional[str] = ""


class ItemAmbienteOut(ItemAmbienteIn):
    id: int

    class Config:
        from_attributes = True


class AmbienteIn(BaseModel):
    nome: str
    estado_conservacao: str
    pintura_nova: Optional[str] = "Não"
    observacoes: Optional[str] = ""
    itens: List[ItemAmbienteIn] = []
    id_cliente: Optional[str] = None


class AmbienteOut(BaseModel):
    id: int
    nome: str
    estado_conservacao: str
    pintura_nova: Optional[str] = "Não"
    observacoes: Optional[str] = ""
    fotos: List[FotoOut] = []
    itens: List[ItemAmbienteOut] = []

    class Config:
        from_attributes = True


# ---------------------- Autenticação ----------------------

class ConfirmarSenhaIn(BaseModel):
    senha: str


class LoginIn(BaseModel):
    email: str
    senha: str


class LoginOut(BaseModel):
    token: str
    corretor: "CorretorOut"


class CorretorOut(BaseModel):
    id: int
    nome: str
    creci: str
    telefone: Optional[str] = ""
    email: str
    administrador: bool = False

    class Config:
        from_attributes = True


class CorretorCriarIn(BaseModel):
    nome: str
    creci: str
    telefone: Optional[str] = ""
    email: str
    senha: str
    administrador: bool = False


class NovaSenhaIn(BaseModel):
    senha: str


class CorretorAdminOut(BaseModel):
    id: int
    nome: str
    creci: str
    email: str
    administrador: bool = False
    ativo: bool = True

    class Config:
        from_attributes = True


class DocumentoOut(BaseModel):
    id: int
    tipo_documento: str

    class Config:
        from_attributes = True


class VistoriaCreate(BaseModel):
    # corretor_id NÃO vem mais do cliente: é sempre o corretor autenticado
    # pelo token, pra ninguém conseguir criar uma vistoria "em nome" de outro.
    tipo_vistoria: str
    numero_contrato: Optional[str] = ""
    vistoria_entrada_id: Optional[int] = None  # obrigatório na prática quando tipo_vistoria == "Saída"
    endereco: str
    tipo_imovel: Optional[str] = ""
    proprietario: Optional[str] = ""
    proprietario_cpf: Optional[str] = ""
    proprietario_rg: Optional[str] = ""
    inquilino: Optional[str] = ""
    inquilino_cpf: Optional[str] = ""
    inquilino_rg: Optional[str] = ""
    observacoes_gerais: Optional[str] = ""


class VistoriaResumoOut(BaseModel):
    """Versão enxuta usada na listagem/histórico (sem carregar tudo)."""
    id: int
    status: str
    tipo_vistoria: str
    numero_contrato: Optional[str] = ""
    endereco: str
    data_vistoria: datetime
    corretor: CorretorOut
    pdf_disponivel: bool = False
    assinatura_status: Optional[str] = None
    situacao: str = "Em andamento"

    class Config:
        from_attributes = True


class SignatarioIn(BaseModel):
    papel: str
    nome: str
    email: Optional[str] = ""
    presencial: bool = False  # True = sem e-mail: o link é aberto na hora, no aparelho


class SignatarioCorrecaoIn(BaseModel):
    email: str
    nome: Optional[str] = None  # opcional: corrige também o nome


class PedidoAssinaturaIn(BaseModel):
    signatarios: List[SignatarioIn]


class SignatarioOut(BaseModel):
    id: int
    papel: str
    nome: str
    email: Optional[str] = ""
    link: Optional[str] = ""
    visualizado_em: Optional[datetime] = None
    assinado_em: Optional[datetime] = None
    recusado_em: Optional[datetime] = None

    class Config:
        from_attributes = True


class PedidoAssinaturaOut(BaseModel):
    id: int
    status: str
    teste: bool = False
    criado_em: datetime
    concluido_em: Optional[datetime] = None
    arquivo_assinado_disponivel: bool = False
    signatarios: List[SignatarioOut] = []


class VistoriaOut(BaseModel):
    id: int
    status: str
    tipo_vistoria: str
    numero_contrato: Optional[str] = ""
    vistoria_entrada_id: Optional[int] = None
    endereco: str
    tipo_imovel: Optional[str]
    proprietario: Optional[str]
    proprietario_cpf: Optional[str] = ""
    proprietario_rg: Optional[str] = ""
    inquilino: Optional[str]
    inquilino_cpf: Optional[str] = ""
    inquilino_rg: Optional[str] = ""
    observacoes_gerais: Optional[str]
    data_vistoria: datetime
    pdf_disponivel: bool = False
    assinatura_status: Optional[str] = None
    situacao: str = "Em andamento"
    reaberta_em: Optional[datetime] = None
    corretor: CorretorOut
    fotos_observacoes: List[FotoOut] = []
    ambientes: List[AmbienteOut] = []
    documentos: List[DocumentoOut] = []

    class Config:
        from_attributes = True


class PaginaVistoriasOut(BaseModel):
    """Resposta paginada do histórico de vistorias."""
    itens: List[VistoriaResumoOut]
    total: int
    pagina: int
    por_pagina: int
    total_paginas: int


class ObservacoesIn(BaseModel):
    observacoes_gerais: Optional[str] = ""
