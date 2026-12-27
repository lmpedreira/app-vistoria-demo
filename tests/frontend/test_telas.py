"""Testes de tela (celular). Rodam o app de verdade, com a API simulada."""
import pytest

from conftest import abrir_passo2

pytestmark = pytest.mark.frontend


def sem_rolagem_lateral(pg):
    return pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")


def test_abre_sem_erros_de_js(pagina):
    assert pagina.evaluate("document.getElementById('view-login').hidden") is True
    assert pagina.erros == []


def test_passos_1_e_2_sem_rolagem_lateral(pagina):
    pagina.evaluate("selecionarVistoria('entrada')")
    pagina.wait_for_timeout(400)
    assert sem_rolagem_lateral(pagina)
    abrir_passo2_apos = pagina
    pagina.fill("#imovel-endereco", "Rua A, 10")
    pagina.click("#btn-step1-next")
    pagina.wait_for_timeout(900)
    assert sem_rolagem_lateral(abrir_passo2_apos)
    assert pagina.erros == []


def test_adicionar_itens_marcados_na_caixa(pagina):
    abrir_passo2(pagina)
    antes = pagina.locator("#itens-ambiente .item-row").count()
    pagina.click("#btn-sugestoes")
    pagina.locator('#sugestoes-chips input[data-nome="Sifão"]').check(force=True)
    pagina.locator('#sugestoes-chips input[data-nome="Rodapé"]').check(force=True)
    assert pagina.inner_text("#btn-add-item-extra").strip() == "Adicionar (2)"
    assert pagina.locator("#itens-ambiente .item-row").count() == antes  # marcar só seleciona
    pagina.fill("#novo-item-nome", "Varal")
    assert pagina.inner_text("#btn-add-item-extra").strip() == "Adicionar (3)"
    pagina.click("#btn-add-item-extra")
    pagina.wait_for_timeout(300)
    assert pagina.locator("#itens-ambiente .item-row").count() == antes + 3
    assert pagina.dialogos_nativos == []
    assert pagina.erros == []


def test_adicionar_sem_nada_mostra_aviso_do_app(pagina):
    abrir_passo2(pagina)
    pagina.click("#btn-add-item-extra")
    caixa = pagina.locator(".modal-fundo--dialogo")
    assert caixa.count() == 1
    assert "Marque um ou mais itens" in caixa.inner_text()
    assert pagina.dialogos_nativos == []  # nada de alert() do navegador
    pagina.click(".modal-fundo--dialogo button[type=submit]")
    assert pagina.locator(".modal-fundo--dialogo").count() == 0


def test_continuar_sem_endereco_usa_aviso_do_app(pagina):
    pagina.evaluate("selecionarVistoria('entrada')")
    pagina.wait_for_timeout(400)
    pagina.click("#btn-step1-next")
    assert "endereço" in pagina.locator(".modal-fundo--dialogo").inner_text().lower()
    assert pagina.dialogos_nativos == []


def test_confirmar_cancelar_e_ok(pagina):
    pagina.evaluate("() => { window.__r = null; appConfirm('Excluir?', {ok:'Excluir', perigo:true}).then(v => { window.__r = v; }); }")
    pagina.click(".modal-fundo--dialogo button:has-text('Cancelar')")
    pagina.wait_for_timeout(100)
    assert pagina.evaluate("window.__r") is False
    pagina.evaluate("() => { window.__r = null; appConfirm('Excluir?', {ok:'Excluir'}).then(v => { window.__r = v; }); }")
    pagina.click(".modal-fundo--dialogo button:has-text('Excluir')")
    pagina.wait_for_timeout(100)
    assert pagina.evaluate("window.__r") is True


def test_senha_curta_nao_passa_no_prompt(pagina):
    pagina.evaluate("() => { window.__r = 'x'; appPrompt('Nova senha', {tipo:'password', minimo:8}).then(v => { window.__r = v; }); }")
    pagina.fill(".modal-fundo--dialogo input", "123")
    pagina.click(".modal-fundo--dialogo button[type=submit]")
    assert "pelo menos 8" in pagina.locator(".modal-fundo--dialogo").inner_text()
    pagina.fill(".modal-fundo--dialogo input", "12345678")
    pagina.click(".modal-fundo--dialogo button[type=submit]")
    pagina.wait_for_timeout(100)
    assert pagina.evaluate("window.__r") == "12345678"


def test_botao_em_andamento_desativa_e_restaura(pagina):
    pagina.evaluate("() => { window.__b = document.getElementById('btn-step1-next'); window.__orig = __b.innerHTML; window.__parar = iniciarProgresso(__b, 'Salvando…'); }")
    assert pagina.evaluate("__b.disabled") is True
    assert "Salvando" in pagina.evaluate("__b.textContent")
    pagina.evaluate("() => { __parar(); }")
    assert pagina.evaluate("__b.disabled") is False
    assert pagina.evaluate("__b.innerHTML === __orig") is True


def test_resumo_dos_ambientes(pagina):
    abrir_passo2(pagina)
    pagina.evaluate("""estado.ambientes = [
      {id:1,nome:'Sala',estadoConservacao:'Bom',pinturaNova:'Sim',fotos:[{id:1}],itens:[]},
      {id:2,nome:'Cozinha',estadoConservacao:'Bom',pinturaNova:'Não',fotos:[],itens:[]}];
      renderizarListaAmbientes()""")
    texto = " ".join(pagina.inner_text("#resumo-ambientes").split())
    assert "2 ambientes" in texto and "1 foto" in texto and "1 sem foto" in texto


def test_alvos_de_toque_tem_44px(pagina):
    abrir_passo2(pagina)
    pagina.evaluate("estado.ambientes=[{id:1,nome:'Sala',estadoConservacao:'Bom',pinturaNova:'Sim',fotos:[],itens:[]}];renderizarListaAmbientes()")
    pequenos = pagina.evaluate("""() => {
      const vis = e => { const r = e.getBoundingClientRect(); const cs = getComputedStyle(e);
        return r.width>0 && r.height>0 && cs.visibility!=='hidden' && !e.closest('[hidden]'); };
      const out = [];
      document.querySelectorAll('button,a[href],select,input:not([type=hidden]):not(.input-oculto):not(.seg-oculto)').forEach(e => {
        if (!vis(e) || e.classList.contains('seg-oculto') || getComputedStyle(e).opacity === '0') return; const r = e.getBoundingClientRect(); const ps = getComputedStyle(e, '::after');
        const ampliado = ps.content !== 'none' && parseFloat(ps.width) >= 44 && parseFloat(ps.height) >= 44;
        if (!ampliado && (r.height < 44 || r.width < 44)) out.push((e.id || e.className || e.tagName) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height));
      });
      return out; }""")
    assert pequenos == []


def test_service_worker_deixa_app_abrir_sem_sinal(pagina, url_base):
    pagina.wait_for_function("navigator.serviceWorker.getRegistration().then(r => !!r && !!r.active)", timeout=8000)
    pagina.reload()
    pagina.wait_for_timeout(1000)
    pagina.ctx.set_offline(True)
    pagina.unroute("**/api/**")
    pagina.reload()
    pagina.wait_for_timeout(1500)
    assert pagina.evaluate("document.getElementById('view-login').hidden") is True  # continuou logado
    assert pagina.evaluate("!document.getElementById('aviso-offline').hidden") is True


def test_historico_e_inicio_abrem_sem_erros(pagina):
    # No celular o menu do topo fica escondido (usa a barra de baixo); o clique por script exercita o mesmo código.
    pagina.evaluate("() => { document.querySelector('.navlink[data-view=\"historico\"]').click(); }")
    pagina.wait_for_timeout(500)
    assert pagina.evaluate("!document.getElementById('view-historico').hidden") is True
    pagina.evaluate("() => { document.querySelector('.navlink[data-view=\"hub\"]').click(); }")
    pagina.wait_for_timeout(500)
    assert pagina.erros == []


def test_data_do_servidor_e_lida_como_utc(navegador, url_base):
    # Contexto em fuso de Brasília: 15:35 UTC deve virar 12:35 (e a virada de dia deve respeitar o fuso).
    ctx = navegador.new_context(timezone_id="America/Sao_Paulo")
    pg = ctx.new_page()
    pg.goto(url_base)
    r = pg.evaluate("""() => [
      dataDoServidor('2026-12-19T15:35:00').toLocaleTimeString('pt-BR', {hour:'2-digit', minute:'2-digit'}),
      dataDoServidor('2026-12-20T02:30:00').toLocaleDateString('pt-BR'),
      dataDoServidor('2026-12-19T15:35:00Z').toISOString()]""")
    ctx.close()
    assert r == ["12:35", "19/12/2026", "2026-12-19T15:35:00.000Z"]


def test_tipo_de_imovel_em_caixa_com_lista_de_icones(pagina):
    pagina.evaluate("selecionarVistoria('entrada')")
    pagina.wait_for_timeout(400)
    assert pagina.locator("#lista-tipo-imovel").is_hidden()
    assert "Apartamento" in pagina.inner_text("#btn-tipo-imovel")
    pagina.click("#btn-tipo-imovel")
    assert pagina.locator("#lista-tipo-imovel").is_visible()
    assert pagina.locator("#lista-tipo-imovel .chk-item svg").count() == 5  # um ícone por opção
    assert sem_rolagem_lateral(pagina)
    pagina.click("#lista-tipo-imovel .chk-item:has-text('Casa')")
    assert pagina.locator("#lista-tipo-imovel").is_hidden()  # escolher fecha a caixa
    assert pagina.input_value("#imovel-tipo") == "Casa"
    assert "Casa" in pagina.inner_text("#btn-tipo-imovel")
    assert pagina.erros == []


def test_ventilador_na_lista_de_itens(pagina):
    abrir_passo2(pagina)
    antes = pagina.locator("#itens-ambiente .item-row").count()
    pagina.click("#btn-sugestoes")
    caixa = pagina.locator('#sugestoes-chips input[data-nome="Ventilador"]')
    assert caixa.count() == 1
    assert pagina.locator('#sugestoes-chips label:has(input[data-nome="Ventilador"]) svg').count() == 1
    caixa.check(force=True)
    pagina.click("#btn-add-item-extra")
    pagina.wait_for_timeout(300)
    assert pagina.locator("#itens-ambiente .item-row").count() == antes + 1
    assert pagina.erros == []
