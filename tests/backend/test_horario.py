"""O banco guarda UTC; o laudo deve mostrar o horário de Brasília."""
from datetime import datetime


def test_hora_do_laudo_em_brasilia(main_mod):
    import pdf_generator as pg
    assert pg.hora_brasil(datetime(2026, 12, 19, 15, 35)).strftime("%d/%m/%Y %H:%M") == "19/12/2026 12:35"


def test_virada_do_dia_usa_a_data_de_brasilia(main_mod):
    import pdf_generator as pg
    d = pg.hora_brasil(datetime(2026, 12, 20, 2, 30))  # 02:30 UTC do dia 20 = 23:30 do dia 19 em Brasília
    assert pg.data_por_extenso(d) == "19 de dezembro de 2026"


def test_sem_data_nao_quebra(main_mod):
    import pdf_generator as pg
    assert pg.hora_brasil(None) is None
