"""
criar_corretor.py
Script de linha de comando para cadastrar o login de um corretor
(nome, CRECI, e-mail e senha). Não existe cadastro público pelo app --- só
quem tem acesso ao servidor (o administrador da imobiliária) pode criar um
novo login, rodando este script.

Como usar (dentro da pasta backend, com o ambiente virtual ativado):

    python criar_corretor.py

E responda as perguntas que aparecerem no terminal.
"""
import getpass
import re

from database import SessionLocal, Base, engine, garantir_colunas
import models
import auth

Base.metadata.create_all(bind=engine)
garantir_colunas()


def validar_email(email: str) -> bool:
    return re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email) is not None


def main():
    print("=== Cadastro de corretor - Imobiliária Exemplo ===\n")

    db = SessionLocal()
    try:
        nome = input("Nome completo: ").strip()
        creci = input("CRECI: ").strip()
        telefone = input("Telefone (opcional): ").strip()

        email = input("E-mail de login: ").strip().lower()
        while not validar_email(email):
            print("E-mail inválido, tente de novo.")
            email = input("E-mail de login: ").strip().lower()

        if db.query(models.Corretor).filter(models.Corretor.email == email).first():
            print(f"\nJá existe um corretor cadastrado com o e-mail {email}.")
            return

        eh_admin = input("É administrador (único perfil que pode excluir vistorias)? (s/N): ").strip().lower() in ("s", "sim")

        senha = getpass.getpass("Senha (não aparece na tela enquanto digita): ")
        confirmacao = getpass.getpass("Confirme a senha: ")
        while senha != confirmacao or len(senha) < 8:
            if senha != confirmacao:
                print("As senhas não coincidem.")
            else:
                print("A senha precisa ter pelo menos 8 caracteres.")
            senha = getpass.getpass("Senha: ")
            confirmacao = getpass.getpass("Confirme a senha: ")

        senha_hash, senha_salt = auth.gerar_hash_senha(senha)

        corretor = models.Corretor(
            nome=nome,
            creci=creci,
            telefone=telefone,
            email=email,
            senha_hash=senha_hash,
            senha_salt=senha_salt,
            administrador=1 if eh_admin else 0,
            ativo=1,
        )
        db.add(corretor)
        db.commit()

        print(f"\nCorretor '{nome}' cadastrado com sucesso! Já pode fazer login no app com esse e-mail e senha.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
