// ---------------------- Menu inicial (hub) ----------------------

let corretorEhAdministrador = false;
let corretorAtual = null;

function iniciaisDoNome(nome) {
  const partes = (nome || "").trim().split(/\s+/).filter(Boolean);
  if (!partes.length) return "VN";
  const primeira = partes[0][0];
  const ultima = partes.length > 1 ? partes[partes.length - 1][0] : "";
  return (primeira + ultima).toUpperCase();
}

async function carregarResumoHub() {
  const ids = ["count-today", "count-month", "count-draft"];
  try {
    const resp = await fetchAutenticado(`${API_BASE}/api/vistorias/resumo`);
    if (!resp.ok) throw new Error(`resumo respondeu ${resp.status}`);
    const r = await resp.json();
    document.getElementById("count-today").textContent = r.hoje;
    document.getElementById("count-month").textContent = r.mes;
    document.getElementById("count-draft").textContent = r.rascunho;
  } catch (e) {
    // Sem resposta válida: mostra "–" em vez de um 0 que pareceria verdadeiro.
    console.error(e);
    ids.forEach((id) => { document.getElementById(id).textContent = "–"; });
  }
}

// ---------------------- Início: retomar, últimas vistorias, navegação inferior, folhas ----------------------
function atualizarNavInferior(ativo) {
  document.body.classList.toggle("com-navinf", !!ativo);
  document.querySelectorAll(".navinf [data-nav]").forEach((b) => b.classList.toggle("at", b.dataset.nav === ativo));
}

function dataCurta(iso) {
  return dataDoServidor(iso).toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" });
}

async function buscarVistoriasDoCorretor(extra, porPagina) {
  try {
    const resp = await fetchAutenticado(`${API_BASE}/api/vistorias?pagina=1&por_pagina=${porPagina}&meus=true${extra}`);
    if (!resp.ok) return null;
    return (await resp.json()).itens || [];
  } catch (e) {
    console.error(e);
    return null;
  }
}

function renderizarRetomar(v) {
  const caixa = document.getElementById("hub-retomar");
  if (!v) { caixa.hidden = true; caixa.innerHTML = ""; return; }
  caixa.hidden = false;
  caixa.innerHTML = `
    <div class="hub2__rot"><i></i>Vistoria em andamento</div>
    <h3>${esc(v.endereco)}</h3>
    <div class="hub2__meta">${esc(v.tipo_vistoria)} · iniciada em ${dataCurta(v.data_vistoria)}</div>
    <div class="hub2__retomar-lin">
      <small>Nº ${v.id}</small>
      <button type="button" class="hub2__pil" id="btn-retomar-hub">Continuar vistoria</button>
    </div>`;
  document.getElementById("btn-retomar-hub").addEventListener("click", () => retomarVistoria(v.id));
}

const SVG_CHECK = '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7"/></svg>';
const SVG_LAPIS = '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20l1-4L16 5l3 3L8 19z"/></svg>';

function renderizarRecentes(itens) {
  const lista = document.getElementById("hub-recentes");
  if (itens === null) { lista.innerHTML = '<p class="hub2__vazio-txt">Não foi possível carregar agora. Puxe para atualizar ou tente de novo em instantes.</p>'; return; }
  if (itens.length === 0) { lista.innerHTML = '<p class="hub2__vazio-txt">Você ainda não fez nenhuma vistoria. Toque em Entrada ou Saída para começar.</p>'; return; }
  lista.innerHTML = "";
  itens.forEach((v) => {
    const concluida = v.status === "Concluída";
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "hub2__lin";
    btn.innerHTML = `
      <span class="hub2__lin-ic ${v.situacao === "Concluída" ? "ok" : concluida ? "ag" : "rs"}">${v.situacao === "Concluída" ? SVG_CHECK : SVG_LAPIS}</span>
      <span class="hub2__lin-tx"><b>${esc(v.endereco)}</b><small>${esc(v.tipo_vistoria)} · ${dataCurta(v.data_vistoria)}</small></span>
      <span class="hub2__chip ${v.situacao === "Concluída" ? "ok" : concluida ? "ag" : "rs"}">${rotuloStatusHub(v)}</span>`;
    btn.addEventListener("click", () => (concluida ? abrirFolhaVistoria(v) : retomarVistoria(v.id)));
    lista.appendChild(btn);
  });
}

function rotuloStatusHub(v) {
  if (v.status !== "Concluída") return "Rascunho";
  return v.situacao === "Concluída" ? "Concluída" : "Aguardando";
}

// Folha de ações de uma vistoria concluída: tudo o que o corretor precisa a um toque,
// sem passar pela lista completa.
function abrirFolhaVistoria(v) {
  const assinado = v.assinatura_status === "Concluído";
  const aguardando = v.assinatura_status === "Aguardando";
  const concluidaTotal = v.situacao === "Concluída";
  const podeAgir = (corretorAtual && v.corretor.id === corretorAtual.id) || corretorEhAdministrador;
  const chips = [concluidaTotal ? `<span class="hcard__chip ok">Concluída</span>` : `<span class="hcard__chip sg sg--esp">Aguardando assinatura</span>`];
  if (assinado) chips.push(`<span class="hcard__chip sg">Assinada digitalmente</span>`);
  else if (concluidaTotal) chips.push(`<span class="hcard__chip sg">Assinada fora do app</span>`);
  else if (aguardando) chips.push(`<span class="hcard__chip sg sg--esp">Falta assinar</span>`);
  else if (v.assinatura_status === "Recusado") chips.push(`<span class="hcard__chip no">Assinatura recusada</span>`);
  document.getElementById("folha-vist-chips").innerHTML = chips.join("");
  document.getElementById("folha-vist-t").textContent = v.endereco || "Endereço não informado";
  document.getElementById("folha-vist-sub").textContent = `${v.tipo_vistoria} · ${dataCurta(v.data_vistoria)} · ${protocoloDaVistoria(v.id)}`;

  const SV = {
    ass: '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20l1-4L16 5l3 3L8 19z"/><path d="M13 20h7"/></svg>',
    pdf: '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M7 3h7l4 4v14H7z"/><path d="M14 3v4h4M12 11v6m-3-3l3 3 3-3"/></svg>',
    edt: '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20l1-4L16 5l3 3L8 19z"/></svg>',
    lst: '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/></svg>',
  };
  const acao = (id, forte, icone, titulo, desc) =>
    `<button type="button" class="folha__op ${forte ? "folha__op--e" : ""}" data-fv="${id}"><span class="hub2__ic">${icone}</span><span><b>${titulo}</b><small>${desc}</small></span></button>`;
  const html = [];
  if (podeAgir && (assinado || !concluidaTotal)) {
    html.push(acao("assinatura", !assinado, SV.ass,
      assinado ? "Ver assinaturas" : aguardando ? "Acompanhar assinaturas" : "Enviar para assinatura",
      assinado ? "Todos assinaram. Veja o certificado." : aguardando ? "Veja quem já assinou e corrija e-mails." : "Proprietário, inquilino e corretor assinam pelo celular."));
  }
  if (v.pdf_disponivel) {
    html.push(acao("pdf", false, SV.pdf, assinado ? "Baixar laudo assinado" : "Baixar laudo em PDF",
      assinado ? "PDF com o certificado de assinatura." : "Versão sem assinaturas digitais."));
  }
  if (podeAgir && !concluidaTotal && !aguardando) {
    html.push(acao("concluir", false, SV.pdf.replace(/<path d="M14.*?"\/>/, '<path d="M5 12.5l4.5 4.5L19 7"/>'), "Concluir sem assinatura digital", "Laudo assinado no papel ou fora do app. Pede sua senha."));
  }
  if (podeAgir && !concluidaTotal) {
    html.push(acao("editar", false, SV.edt, "Editar vistoria", aguardando ? "Pede sua senha. Atenção: o laudo enviado para assinatura não muda." : "Pede sua senha para reabrir."));
  }
  if (concluidaTotal) html.push(`<p class="folha__nota">Vistoria concluída: o laudo não pode mais ser editado, para manter a validade do registro.</p>`);
  else if (aguardando) html.push(`<p class="folha__nota">Esta vistoria fica como Aguardando assinatura até todos assinarem. Para concluir sem assinatura digital, cancele antes o pedido de assinatura.</p>`);
  html.push(acao("lista", false, SV.lst, "Ver em Vistorias", "Abrir a lista completa."));
  const caixa = document.getElementById("folha-vist-acoes");
  caixa.innerHTML = html.join("");
  caixa.querySelectorAll("[data-fv]").forEach((b) => b.addEventListener("click", () => {
    const k = b.dataset.fv;
    fecharFolhas();
    if (k === "assinatura") abrirAssinatura(v.id);
    else if (k === "pdf") baixarPdfVistoria(v.id, assinado ? `laudo_vistoria_${v.id}_assinado.pdf` : undefined);
    else if (k === "editar") pedirSenhaParaEditar(v.id);
    else if (k === "concluir") pedirSenhaParaConcluir(v.id);
    else abrirVistoriasSalvas({ meus: true });
  }));
  abrirFolha("folha-vistoria");
}

async function carregarInicio() {
  const [rascunhos, recentes] = await Promise.all([
    buscarVistoriasDoCorretor("&status=" + encodeURIComponent("Em andamento"), 1),
    buscarVistoriasDoCorretor("", 5),
  ]);
  renderizarRetomar(rascunhos && rascunhos[0]);
  renderizarRecentes(recentes);
}

let folhaAberta = null;
function abrirFolha(id) {
  fecharFolhas();
  const folha = document.getElementById(id);
  const veu = document.getElementById("folha-veu");
  folha.hidden = false;
  veu.hidden = false;
  void folha.offsetWidth;
  folha.classList.add("on");
  veu.classList.add("on");
  folhaAberta = id;
}
function fecharFolhas() {
  if (!folhaAberta) return;
  const folha = document.getElementById(folhaAberta);
  const veu = document.getElementById("folha-veu");
  folha.classList.remove("on");
  veu.classList.remove("on");
  setTimeout(() => { folha.hidden = true; veu.hidden = true; }, 300);
  folhaAberta = null;
}
document.getElementById("folha-veu").addEventListener("click", fecharFolhas);
document.querySelectorAll("[data-fechar-folha]").forEach((b) => b.addEventListener("click", fecharFolhas));
document.addEventListener("keydown", (ev) => { if (ev.key === "Escape") fecharFolhas(); });
document.querySelectorAll("[data-nova]").forEach((b) => b.addEventListener("click", () => { fecharFolhas(); selecionarVistoria(b.dataset.nova); }));
document.getElementById("conta-corretores").addEventListener("click", () => { fecharFolhas(); abrirCorretores(); });
document.getElementById("conta-sair").addEventListener("click", () => { fecharFolhas(); fazerLogout(); });
document.getElementById("nav-inicio").addEventListener("click", mostrarHub);
document.getElementById("nav-nova").addEventListener("click", () => abrirFolha("folha-nova"));
document.getElementById("nav-vistorias").addEventListener("click", () => abrirVistoriasSalvas());
document.getElementById("nav-conta").addEventListener("click", () => abrirFolha("folha-conta"));

function esconderTelasInternas() {
  document.getElementById("view-wizard").hidden = true;
  document.getElementById("view-historico").hidden = true;
  document.getElementById("view-hub").hidden = true;
}

function mostrarHub() {
  comTransicao(window.__vindoDoLogin ? "entrar" : "voltar", () => {
    esconderTelasInternas();
    document.body.classList.add("is-hub");
    document.getElementById("nav-logado").hidden = true;
    document.getElementById("view-hub").hidden = false;
    atualizarNavInferior("inicio");
    window.scrollTo(0, 0);
  });
  carregarResumoHub();
  carregarInicio();
}

function marcarNavAtiva(view) {
  document.querySelectorAll(".navlink[data-view]").forEach((b) => b.classList.toggle("is-active", b.dataset.view === view));
}

function entrarEmTelaInterna(view) {
  const doHub = document.body.classList.contains("is-hub");
  comTransicao(doHub ? "avancar" : "trocar", () => {
    esconderTelasInternas();
    document.body.classList.remove("is-hub");
    document.getElementById("nav-logado").hidden = false;
    document.getElementById("view-" + view).hidden = false;
    atualizarNavInferior(view === "historico" ? "vistorias" : null);
    marcarNavAtiva(view);
    window.scrollTo(0, 0);
  });
}

function mostrarAppLogado(corretor) {
  const vindoDoLogin = document.body.classList.contains("is-login");
  window.__vindoDoLogin = vindoDoLogin;
  // ao abrir o app já logado não há o que animar; só anima a saída da tela de login
  if (vindoDoLogin && document.querySelector("#view-login:not([hidden])")) comTransicao("entrar", () => mostrarAppLogadoAgora(corretor));
  else mostrarAppLogadoAgora(corretor);
  window.__vindoDoLogin = false;
}

function mostrarAppLogadoAgora(corretor) {
  corretorAtual = corretor;
  corretorEhAdministrador = !!corretor.administrador;
  document.body.classList.remove("is-login");
  document.getElementById("view-login").hidden = true;
  document.getElementById("nav-corretor-nome").textContent = corretor.nome;
  document.getElementById("broker-name").textContent = corretor.nome;
  const hora = new Date().getHours();
  const saudacaoEl = document.querySelector(".hub2__ola small");
  if (saudacaoEl) saudacaoEl.textContent = hora < 12 ? "Bom dia," : hora < 18 ? "Boa tarde," : "Boa noite,";
  document.getElementById("broker-avatar").textContent = iniciaisDoNome(corretor.nome);
  document.getElementById("conta-corretores").hidden = !corretorEhAdministrador;
  document.getElementById("conta-nome").textContent = corretor.nome;
  document.getElementById("conta-avatar").textContent = iniciaisDoNome(corretor.nome);
  document.getElementById("conta-detalhe").textContent = [corretor.creci, corretor.email].filter(Boolean).join(" · ");
  mostrarHub();
  FilaFotos.atualizarAviso();
  FilaFotos.enviarPendentes();
}

// Ações dos cartões do menu inicial
function reiniciarWizard(tipo) {
  estado.vistoriaId = null;
  estado.tipoVistoria = tipo;
  estado.ambientes = [];
  estado.fotosObs = [];
  estado.reaberta = false;
  document.getElementById("aviso-edicao").hidden = true;

  document.querySelectorAll("#view-wizard input, #view-wizard textarea").forEach((el) => (el.value = ""));
  document.getElementById("imovel-tipo").selectedIndex = 0;
  renderizarListaAmbientes();
  renderizarFotosObs();

  document.getElementById("tipo-vistoria-select").value = tipo;
  document.getElementById("tipo-selecionado").textContent = tipo === "Saída" ? "Vistoria de saída" : "Vistoria de entrada";
  const vinculo = document.getElementById("campo-vistoria-entrada-vinculada");
  vinculo.hidden = tipo !== "Saída";
  if (tipo === "Saída") carregarEntradasDisponiveis();
  entrarModoNovoAmbiente();
  irParaPasso(1);
}

function selecionarVistoria(qual) {
  reiniciarWizard(qual === "saida" ? "Saída" : "Entrada");
  entrarEmTelaInterna("wizard");
}

async function retomarVistoria(id) {
  try {
    const resp = await fetchAutenticado(`${API_BASE}/api/vistorias/${id}`);
    if (!resp.ok) throw new Error("falha");
    const v = await resp.json();
    if (v.status !== "Em andamento") {
      appAlert("Esta vistoria já foi concluída. Use o botão Editar (pede sua senha) para alterá-la.");
      return;
    }
    reiniciarWizard(v.tipo_vistoria);
    estado.vistoriaId = v.id;
    const campos = {
      "imovel-endereco": v.endereco,
      "imovel-numero-contrato": v.numero_contrato,
      "imovel-proprietario": v.proprietario,
      "imovel-proprietario-cpf": v.proprietario_cpf,
      "imovel-proprietario-rg": v.proprietario_rg,
      "imovel-inquilino": v.inquilino,
      "imovel-inquilino-cpf": v.inquilino_cpf,
      "imovel-inquilino-rg": v.inquilino_rg,
      "imovel-observacoes": v.observacoes_gerais,
    };
    Object.entries(campos).forEach(([campo, valor]) => (document.getElementById(campo).value = valor || ""));
    if (v.tipo_imovel) document.getElementById("imovel-tipo").value = v.tipo_imovel;
    if (v.tipo_vistoria === "Saída") {
      await carregarEntradasDisponiveis();
      document.getElementById("vistoria-entrada-select").value = v.vistoria_entrada_id || "";
    }
    estado.ambientes = (v.ambientes || []).map((a) =>
      paraEntradaDeLista(a, (a.fotos || []).map((f) => ({ id: f.id, urlLocal: null })))
    );
    renderizarListaAmbientes();
    estado.fotosObs = (v.fotos_observacoes || []).map((f) => ({ id: f.id, urlLocal: null }));
    estado.reaberta = !!v.reaberta_em;
    document.getElementById("aviso-edicao").hidden = !estado.reaberta;
    renderizarFotosObs();
    entrarEmTelaInterna("wizard");
    irParaPasso(2);
    FilaFotos.enviarPendentes();
  } catch (e) {
    if (e.message !== "Não autenticado") appAlert("Não foi possível abrir a vistoria agora. Verifique a conexão e tente de novo.");
    console.error(e);
  }
}

function abrirVistoriasSalvas(filtro) {
  filtroHistorico.status = (filtro && filtro.status) || "";
  filtroHistorico.meus = !!(filtro && filtro.meus);
  filtroHistorico.busca = "";
  entrarEmTelaInterna("historico");
  carregarHistorico(1);
}

async function fazerLogout() {
  const aviso = FilaFotos.temPendentes()
    ? "Há fotos aguardando envio. Elas ficam guardadas neste celular e são enviadas quando você entrar de novo com sinal. Deseja sair mesmo assim?"
    : "Deseja realmente sair da conta?";
  if (!(await appConfirm(aviso, { titulo: "Sair da conta", ok: "Sair" }))) return;
  limparToken();
  corretorEhAdministrador = false;
  corretorAtual = null;
  FilaFotos.atualizarAviso();
  mostrarTelaLogin();
}

const ICONE_CARREGANDO = '<svg class="login-spinner" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" aria-hidden="true"><path d="M21 12a9 9 0 1 1-6.2-8.55"/></svg>';
const ICONE_OK = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 6 9 17l-5-5"/></svg>';
const DURACAO_SUCESSO_LOGIN_MS = 800;

function restaurarBotaoLogin() {
  const btn = document.getElementById("btn-login");
  if (!btn) return;
  btn.disabled = false;
  btn.innerHTML = "<span id=\"btn-login-texto\">Entrar</span>" + '<span aria-hidden="true">→</span>';
}

function definirFaseLogin(fase) {
  const btn = document.getElementById("btn-login");
  if (fase === "verificando") {
    btn.disabled = true;
    btn.innerHTML = ICONE_CARREGANDO + "<span>Verificando acesso...</span>";
  } else if (fase === "sucesso") {
    btn.disabled = true;
    btn.innerHTML = ICONE_OK + "<span>Acesso liberado</span>";
  } else {
    restaurarBotaoLogin();
  }
}

document.getElementById("btn-ver-senha").addEventListener("click", () => {
  const campo = document.getElementById("login-senha");
  const mostrar = campo.type === "password";
  campo.type = mostrar ? "text" : "password";
  document.getElementById("icone-olho").hidden = mostrar;
  document.getElementById("icone-olho-fechado").hidden = !mostrar;
  const rotulo = mostrar ? "Ocultar senha" : "Mostrar senha";
  const botao = document.getElementById("btn-ver-senha");
  botao.setAttribute("aria-label", rotulo);
  botao.title = rotulo;
});

document.getElementById("btn-login").addEventListener("click", async () => {
  const email = document.getElementById("login-email").value.trim();
  const senha = document.getElementById("login-senha").value;
  const campoErro = document.getElementById("erro-login");
  const tela = document.getElementById("view-login");
  if (document.getElementById("btn-login").disabled) return;
  campoErro.hidden = true;

  if (!email || !senha) {
    campoErro.textContent = "Preencha e-mail e senha.";
    campoErro.hidden = false;
    return;
  }

  definirFaseLogin("verificando");
  try {
    const resp = await fetch(`${API_BASE}/api/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, senha }),
    });
    if (!resp.ok) {
      const erro = await resp.json().catch(() => ({}));
      campoErro.textContent = erro.detail || "E-mail ou senha incorretos.";
      campoErro.hidden = false;
      definirFaseLogin("idle");
      return;
    }
    const dados = await resp.json();
    salvarToken(dados.token);
    try { localStorage.setItem("vn_ultimo_email", email); } catch (_) {}
    definirFaseLogin("sucesso");
    tela.classList.add("is-success");
    await new Promise((r) => setTimeout(r, DURACAO_SUCESSO_LOGIN_MS));
    document.getElementById("login-senha").value = "";
    mostrarAppLogado(dados.corretor);
  } catch (e) {
    campoErro.textContent = "Não foi possível conectar ao servidor.";
    campoErro.hidden = false;
    definirFaseLogin("idle");
    console.error(e);
  }
});

document.getElementById("login-senha").addEventListener("keydown", (ev) => {
  if (ev.key === "Enter") document.getElementById("btn-login").click();
});
document.getElementById("login-email").addEventListener("keydown", (ev) => {
  if (ev.key === "Enter") document.getElementById("login-senha").focus();
});

document.getElementById("btn-sair").addEventListener("click", fazerLogout);

// Ao abrir a página, se já existir um token desta aba, confirma com o
// servidor se ele ainda é válido antes de pular direto pro app.
async function verificarLoginInicial() {
  const token = obterToken();
  if (!token) {
    mostrarTelaLogin();
    return;
  }
  try {
    const resp = await fetch(`${API_BASE}/api/auth/eu`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!resp.ok) throw new Error("token inválido");
    const corretor = await resp.json();
    try { sessionStorage.setItem("vn_corretor", JSON.stringify(corretor)); } catch (_) {}
    mostrarAppLogado(corretor);
  } catch (e) {
    // Sem sinal (TypeError do fetch): mantém quem já estava logado nesta aba, em vez de mandar para o login.
    let guardado = null;
    try { guardado = JSON.parse(sessionStorage.getItem("vn_corretor") || "null"); } catch (_) {}
    if (e instanceof TypeError && guardado) {
      mostrarAppLogado(guardado);
      return;
    }
    limparToken();
    mostrarTelaLogin();
  }
}
