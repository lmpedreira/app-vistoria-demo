// ---------------------- Fluidez entre telas ----------------------
// Usa a View Transitions API (Chrome/Android, Safari recente). Sem suporte, ou com "movimento reduzido",
// a troca acontece na hora, como antes. Só anima transform/opacidade (barato para o celular).
function reduzMovimento() { return window.matchMedia("(prefers-reduced-motion: reduce)").matches; }
let transicaoAtiva = false;
function comTransicao(tipo, mudar) {
  if (transicaoAtiva || !document.startViewTransition || reduzMovimento()) { mudar(); return; }
  const raiz = document.documentElement;
  raiz.dataset.vt = tipo;
  let t;
  try { t = document.startViewTransition(() => { transicaoAtiva = true; try { mudar(); } finally { transicaoAtiva = false; } }); }
  catch (_) { delete raiz.dataset.vt; mudar(); return; }
  t.ready.catch(() => {});
  t.finished.catch(() => {}).finally(() => { delete raiz.dataset.vt; });
}
let passoAtualFluido = 1;

// app.js — lógica do app de Vistoria Imobiliária Exemplo
// Toda a comunicação com o backend Python (FastAPI) acontece aqui via fetch().

const API_BASE = ""; // vazio = mesmo host que serve o frontend (FastAPI serve os dois juntos)
const CHAVE_TOKEN = "vn_token";

const CORES_ESTADO = {
  "Ótimo": "#2E7D32",
  "Bom": "#3F7D3D",
  "Regular": "#B25E00",
  "Ruim": "#B3261E",
};

const CLASSE_COR_ESTADO = {
  "Ótimo": "cor-otimo",
  "Bom": "cor-bom",
  "Regular": "cor-regular",
  "Ruim": "cor-ruim",
};

const ITENS_BASICOS = ["Portas", "Maçaneta", "Janelas", "Paredes", "Luminárias", "Piso", "Tomadas"];
const ITENS_COM_HIDRAULICA = ["Portas", "Maçaneta", "Janelas", "Paredes", "Luminárias", "Piso", "Tomadas", "Pia", "Torneira", "Sifão"];
const ITENS_PADRAO_LISTA = ITENS_BASICOS;

const ITENS_POR_TIPO_AMBIENTE = {
  "Sala": ITENS_BASICOS,
  "Quarto": ITENS_BASICOS,
  "Cozinha": ITENS_COM_HIDRAULICA,
  "Banheiro": ITENS_COM_HIDRAULICA,
  "Área de Serviço": ITENS_COM_HIDRAULICA,
  "Outros": ITENS_COM_HIDRAULICA,
};

// Estado da vistoria em andamento (fica só na memória do navegador)
// Escapa texto vindo de usuários antes de inserir em innerHTML (evita injeção de HTML/JS).
function esc(valor) {
  return String(valor ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

const estado = {
  vistoriaId: null,
  tipoVistoria: "Entrada",
  ambientes: [], // { id, nome, estadoConservacao, pinturaNova, fotos, itens }
  fotosObs: [], // fotos das observações gerais: { id, urlLocal }
  reaberta: false, // true quando é uma vistoria concluída reaberta para edição
};

// ======================================================================
// AUTENTICAÇÃO
// Guardamos o token em sessionStorage (não localStorage) — sobrevive a um
// recarregamento de página (importante: no celular, abrir a câmera às vezes
// faz o navegador recarregar a página em segundo plano) mas não fica salvo
// para sempre no aparelho depois que a aba/app é fechado.
// ======================================================================

function obterToken() {
  return sessionStorage.getItem(CHAVE_TOKEN);
}

function salvarToken(token) {
  sessionStorage.setItem(CHAVE_TOKEN, token);
}

function limparToken() {
  sessionStorage.removeItem(CHAVE_TOKEN);
  try { sessionStorage.removeItem("vn_corretor"); } catch (_) {}
}

// Toda chamada à API (exceto login) passa por aqui, pra sempre mandar o
// cabeçalho Authorization. Se o servidor responder 401 (sessão expirada ou
// inválida), já derruba a pessoa pra tela de login automaticamente.
async function fetchAutenticado(url, opts = {}) {
  const token = obterToken();
  const headers = { ...(opts.headers || {}) };
  if (token) headers["Authorization"] = `Bearer ${token}`;

  const resp = await fetch(url, { ...opts, headers });
  if (resp.status === 401) {
    limparToken();
    mostrarTelaLogin("Sua sessão expirou. Faça login novamente.");
    throw new Error("Não autenticado");
  }
  return resp;
}

function mostrarTelaLogin(mensagemErro) {
  document.body.classList.add("is-login");
  document.getElementById("view-login").classList.remove("is-success");
  restaurarBotaoLogin();
  document.getElementById("view-login").hidden = false;
  document.getElementById("view-wizard").hidden = true;
  document.getElementById("view-historico").hidden = true;
  document.getElementById("view-hub").hidden = true;
  document.body.classList.remove("is-hub");
  atualizarNavInferior(null);
  document.getElementById("nav-logado").hidden = true;

  const campoErro = document.getElementById("erro-login");
  if (mensagemErro) {
    campoErro.textContent = mensagemErro;
    campoErro.hidden = false;
  } else {
    campoErro.hidden = true;
  }
  // conveniência: já traz o último e-mail usado neste aparelho e leva o cursor para a senha
  try {
    const campoEmail = document.getElementById("login-email");
    const ultimo = localStorage.getItem("vn_ultimo_email");
    if (ultimo && !campoEmail.value) campoEmail.value = ultimo;
    if (campoEmail.value) {
      setTimeout(() => { if (!document.getElementById("view-login").hidden) document.getElementById("login-senha").focus({ preventScroll: true }); }, 450);
    }
  } catch (_) {}
}

// O servidor envia datas em UTC sem o "Z" no fim; sem ele o navegador as leria como hora local (errado em até 3 h).
function dataDoServidor(texto) {
  if (!texto) return new Date(NaN);
  return new Date(/(Z|[+-]\d\d:?\d\d)$/.test(texto) ? texto : texto + "Z");
}
