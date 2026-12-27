"""
database.py
Configuração da conexão com o banco de dados SQLite usando SQLAlchemy.
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# Arquivo do banco (SQLite fica salvo localmente, sem precisar instalar servidor de banco)
import config

SQLALCHEMY_DATABASE_URL = f"sqlite:///{config.DB_PATH}"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    """Dependency do FastAPI: abre uma sessão de banco e garante que ela feche depois."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def garantir_colunas():
    """Bancos criados antes de uma atualização não têm as colunas novas; adiciona sem perder dados."""
    from sqlalchemy import text, inspect
    insp = inspect(engine)
    for tabela in ("ambientes", "fotos"):
        if tabela in insp.get_table_names():
            cols = {c["name"] for c in insp.get_columns(tabela)}
            if "id_cliente" not in cols:
                with engine.begin() as con:
                    con.execute(text(f"ALTER TABLE {tabela} ADD COLUMN id_cliente VARCHAR(40)"))
    if "corretores" in insp.get_table_names():
        colunas = {c["name"] for c in insp.get_columns("corretores")}
        if "administrador" not in colunas:
            with engine.begin() as con:
                con.execute(text("ALTER TABLE corretores ADD COLUMN administrador INTEGER DEFAULT 0"))
    if "vistorias" in insp.get_table_names():
        colunas = {c["name"] for c in insp.get_columns("vistorias")}
        if "concluida_em" not in colunas:
            with engine.begin() as con:
                con.execute(text("ALTER TABLE vistorias ADD COLUMN concluida_em DATETIME"))
        if "concluida_fora_app_em" not in colunas:
            with engine.begin() as con:
                con.execute(text("ALTER TABLE vistorias ADD COLUMN concluida_fora_app_em DATETIME"))
        if "reaberta_em" not in colunas:
            with engine.begin() as con:
                con.execute(text("ALTER TABLE vistorias ADD COLUMN reaberta_em DATETIME"))
        # Laudos já concluídos antes desta coluna existir: usa a data de criação como aproximação.
        with engine.begin() as con:
            con.execute(text(
                "UPDATE vistorias SET concluida_em = criado_em "
                "WHERE status = 'Concluída' AND concluida_em IS NULL"
            ))
