"""
definir_administrador.py
Torna um corretor já cadastrado administrador (ou remove o perfil).
Só o administrador pode excluir vistorias.

Uso (dentro da pasta backend):
    python definir_administrador.py email@dominio.com          # torna administrador
    python definir_administrador.py email@dominio.com --remover  # remove o perfil
"""
import sys

from database import SessionLocal, Base, engine, garantir_colunas
import models

Base.metadata.create_all(bind=engine)
garantir_colunas()


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    email = sys.argv[1].strip().lower()
    remover = "--remover" in sys.argv[2:]
    db = SessionLocal()
    try:
        corretor = db.query(models.Corretor).filter(models.Corretor.email == email).first()
        if not corretor:
            print(f"Nenhum corretor com o e-mail {email}.")
            return
        corretor.administrador = 0 if remover else 1
        db.commit()
        print(f"{corretor.nome} {'deixou de ser' if remover else 'agora é'} administrador.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
