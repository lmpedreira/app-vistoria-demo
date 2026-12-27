"""Os ícones do PDF devem seguir as mesmas regras de nome do app."""
import os

import pytest


@pytest.mark.parametrize("nome,arquivo", [
    ("Cozinha", "ic_a_cozinha.png"), ("Sala de estar", "ic_a_sala.png"), ("Banheiro social", "ic_a_banheiro.png"),
    ("Quarto casal", "ic_a_quarto.png"), ("Garagem", "ic_a_garagem.png"), ("Coisa qualquer", "ic_a_outros.png"),
])
def test_icone_de_ambiente(main_mod, nome, arquivo):
    import pdf_generator as pg
    img = pg._icone_pdf("a", nome, 10)
    assert img != ""
    assert os.path.basename(img.filename) == arquivo


@pytest.mark.parametrize("nome,arquivo", [
    ("Pia", "ic_i_pia.png"), ("Sifão", "ic_i_sifao.png"), ("Maçaneta", "ic_i_macaneta.png"), ("Ventilador de teto", "ic_i_ventilador.png"), ("Item esquisito", "ic_i_padrao.png"),
])
def test_icone_de_item(main_mod, nome, arquivo):
    import pdf_generator as pg
    img = pg._icone_pdf("i", nome, 10)
    assert os.path.basename(img.filename) == arquivo


def test_icone_tomada_e_o_novo(main_mod):
    import pdf_generator as pg
    img = pg._icone_pdf("i", "Tomadas", 10)
    assert os.path.basename(img.filename) == "ic_i_tomada.png"
