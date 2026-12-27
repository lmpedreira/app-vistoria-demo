// ---------------------- Ícones dos ambientes ----------------------

const SVG_AMB = (corpo) => `<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${corpo}</svg>`;
const ICONES_AMBIENTE = {
  sala: SVG_AMB('<path d="M5 11V8a3 3 0 0 1 3-3h8a3 3 0 0 1 3 3v3"/><path d="M3 13a2 2 0 0 1 4 0v2h10v-2a2 2 0 0 1 4 0v5H3z"/><path d="M6 18v2M18 18v2"/>'),
  quarto: SVG_AMB('<path d="M3 19V6"/><path d="M3 14h18v5"/><path d="M21 14v-1a3 3 0 0 0-3-3h-7v4"/><circle cx="7" cy="10.5" r="1.6"/>'),
  cozinha: SVG_AMB('<path d="M4 11h16v6a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3z"/><path d="M2 13h2M20 13h2"/><path d="M9 3.5c0 1.4 1 1.4 1 2.8M14 3.5c0 1.4 1 1.4 1 2.8"/>'),
  banheiro: SVG_AMB('<path d="M3 12h18v2.5a4.5 4.5 0 0 1-4.5 4.5h-9A4.5 4.5 0 0 1 3 14.5z"/><path d="M6 12V6.5a2.3 2.3 0 0 1 4.3-1.1"/><path d="M7 19l-1 2M17 19l1 2"/>'),
  servico: SVG_AMB('<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M4 8h16"/><circle cx="12" cy="14.5" r="3.6"/><path d="M7.5 5.5h.01M10.5 5.5h.01"/>'),
  garagem: SVG_AMB('<path d="M5 16V11l1.8-4.2A2 2 0 0 1 8.6 5.5h6.8a2 2 0 0 1 1.8 1.3L19 11v5"/><path d="M3.5 16h17v2.5h-17z"/><path d="M5 11h14"/><circle cx="7.5" cy="13.5" r=".6"/><circle cx="16.5" cy="13.5" r=".6"/>'),
  escritorio: SVG_AMB('<rect x="3" y="4.5" width="18" height="11.5" rx="1.6"/><path d="M8 20h8M12 16v4"/>'),
  externa: SVG_AMB('<path d="M12 21v-7"/><path d="M12 3a4.6 4.6 0 0 0-3.8 7.2A3.8 3.8 0 0 0 12 15a3.8 3.8 0 0 0 3.8-4.8A4.6 4.6 0 0 0 12 3z"/><path d="M8 21h8"/>'),
  outros: SVG_AMB('<path d="M5 21V4.5A1.5 1.5 0 0 1 6.5 3h11A1.5 1.5 0 0 1 19 4.5V21"/><path d="M3 21h18"/><path d="M15 12.5h.01"/>'),
};

function chaveIconeAmbiente(nome) {
  const n = String(nome || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  if (/quarto|suite|dormit/.test(n)) return "quarto";
  if (/cozinha|copa/.test(n)) return "cozinha";
  if (/banheiro|lavabo|wc|sanitario/.test(n)) return "banheiro";
  if (/servico|lavanderia/.test(n)) return "servico";
  if (/garagem|vaga/.test(n)) return "garagem";
  if (/escritorio|home office|biblioteca/.test(n)) return "escritorio";
  if (/varanda|sacada|quintal|jardim|area externa|churrasq/.test(n)) return "externa";
  if (/sala|estar|jantar|living|hall/.test(n)) return "sala";
  return "outros";
}
const iconeAmbiente = (nome) => ICONES_AMBIENTE[chaveIconeAmbiente(nome)];

// Os tipos de ambiente viram botões com ícone (o select continua por baixo, escondido)
const ROTULO_TIPO_AMB = { "Área de Serviço": "Área de serviço", Outros: "Outro" };
const CHAVE_TIPO_AMB = { Sala: "sala", Quarto: "quarto", Cozinha: "cozinha", Banheiro: "banheiro", "Área de Serviço": "servico", Outros: "outros" };
function sincronizarTiposAmbiente() {
  const select = document.getElementById("ambiente-nome");
  const caixa = document.getElementById("amb-tipos");
  if (!select || !caixa) return;
  if (!caixa.children.length) {
    Array.from(select.options).forEach((op) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "amb-tipo";
      b.dataset.valor = op.value;
      b.setAttribute("role", "radio");
      b.innerHTML = `${ICONES_AMBIENTE[CHAVE_TIPO_AMB[op.value] || "outros"]}<span>${esc(ROTULO_TIPO_AMB[op.value] || op.value)}</span>`;
      b.addEventListener("click", () => {
        if (select.value === op.value) return;
        select.value = op.value;
        select.dispatchEvent(new Event("change", { bubbles: true }));
      });
      caixa.appendChild(b);
    });
  }
  Array.from(caixa.children).forEach((b) => {
    const ligado = b.dataset.valor === select.value;
    b.classList.toggle("is-on", ligado);
    b.setAttribute("aria-checked", ligado ? "true" : "false");
  });
}

// ---------------------- Ícones dos itens do ambiente ----------------------

const ICONES_ITEM = {
  porta: SVG_AMB('<path d="M6 21V4.5A1.5 1.5 0 0 1 7.5 3h9A1.5 1.5 0 0 1 18 4.5V21"/><path d="M4 21h16"/><path d="M14.5 12h.01"/>'),
  macaneta: SVG_AMB('<rect x="3" y="3" width="6.5" height="18" rx="2.2"/><path d="M6.2 12h12.3a1.6 1.6 0 0 1 0 3.2H16"/>'),
  janela: SVG_AMB('<rect x="4" y="3" width="16" height="18" rx="1.5"/><path d="M12 3v18M4 12h16"/>'),
  parede: SVG_AMB('<rect x="3" y="4" width="18" height="16" rx="1"/><path d="M3 9.3h18M3 14.7h18M9 4v5.3M15 9.3v5.4M9 14.7V20"/>'),
  luminaria: SVG_AMB('<path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/>'),
  piso: SVG_AMB('<path d="M3 18 6.5 9h11L21 18z"/><path d="M5 13.5h14M12 9v9"/>'),
  tomada: SVG_AMB('<path d="M12 22v-5"/><path d="M9 8V2"/><path d="M15 8V2"/><path d="M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8Z"/>'),
  interruptor: SVG_AMB('<rect x="7" y="3" width="10" height="18" rx="2.2"/><rect x="10" y="8.5" width="4" height="7" rx="1"/>'),
  pia: SVG_AMB('<path d="M3 12h18v2a5 5 0 0 1-5 5H8a5 5 0 0 1-5-5z"/><path d="M9 12V6.5A2.5 2.5 0 0 1 11.5 4H15v2"/>'),
  torneira: SVG_AMB('<path d="M4 9h9a3 3 0 0 1 3 3v2"/><path d="M7 9V6M5 6h4"/><path d="M16 17.5h.01M16 20.5h.01"/>'),
  sifao: SVG_AMB('<path d="M7 3v7a5 5 0 0 0 10 0V8"/><path d="M5 3h4M15 8h4"/>'),
  chuveiro: SVG_AMB('<path d="M5 20V9a5 5 0 0 1 5-5h3"/><path d="M13 4a6 6 0 0 1 6 6h-6z"/><path d="M14 14h.01M17 14h.01M13 17h.01M16 17h.01M19 17h.01"/>'),
  vaso: SVG_AMB('<path d="M8 3h7a1 1 0 0 1 1 1v5H7V4a1 1 0 0 1 1-1z"/><path d="M4 11h16a8 8 0 0 1-4 7v3H8v-3a8 8 0 0 1-4-7z"/>'),
  box: SVG_AMB('<rect x="4" y="3" width="16" height="18" rx="1"/><path d="M12 3v18M9 11v2M15 11v2"/>'),
  teto: SVG_AMB('<path d="M3 4h18"/><path d="M3 9h18"/><path d="M8 4v5M14 4v5"/><path d="M12 13v3M9 19h6"/>'),
  armario: SVG_AMB('<rect x="4" y="3" width="16" height="18" rx="1.5"/><path d="M4 9h16M4 15h16"/><path d="M12 6h.01M12 12h.01M12 18h.01"/>'),
  bancada: SVG_AMB('<path d="M3 10h18v3H3z"/><path d="M5 13v7M19 13v7"/><path d="M8 10V7h4v3"/>'),
  rodape: SVG_AMB('<path d="M3 4v12"/><path d="M3 16h18v3.5H3z"/><path d="M8 4v12"/>'),
  ventilador: SVG_AMB('<path d="M10.827 16.379a6.082 6.082 0 0 1-8.618-7.002l5.412 1.45a6.082 6.082 0 0 1 7.002-8.618l-1.45 5.412a6.082 6.082 0 0 1 8.618 7.002l-5.412-1.45a6.082 6.082 0 0 1-7.002 8.618l1.45-5.412Z"/><path d="M12 12v.01"/>'),
  padrao: SVG_AMB('<path d="M12 3 4 7.5v9L12 21l8-4.5v-9z"/><path d="M4 7.5 12 12l8-4.5M12 12v9"/>'),
};
function iconeItem(nome) {
  const n = String(nome || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  let k = "padrao";
  if (/macaneta|fechadura|trinco/.test(n)) k = "macaneta";
  else if (/porta/.test(n)) k = "porta";
  else if (/janela|vidro|esquadria/.test(n)) k = "janela";
  else if (/parede|muro/.test(n)) k = "parede";
  else if (/lumin|lampada|lustre|iluminacao/.test(n)) k = "luminaria";
  else if (/piso|chao|revestimento|azulejo/.test(n)) k = "piso";
  else if (/tomada/.test(n)) k = "tomada";
  else if (/interruptor/.test(n)) k = "interruptor";
  else if (/torneira|registro/.test(n)) k = "torneira";
  else if (/sifao|ralo/.test(n)) k = "sifao";
  else if (/pia|cuba|lavatorio/.test(n)) k = "pia";
  else if (/chuveiro|ducha/.test(n)) k = "chuveiro";
  else if (/vaso|sanitario|privada/.test(n)) k = "vaso";
  else if (/box/.test(n)) k = "box";
  else if (/ventilador|ventoinha/.test(n)) k = "ventilador"; // antes de "teto": "ventilador de teto"
  else if (/teto|forro/.test(n)) k = "teto";
  else if (/armario|gaveta|guarda/.test(n)) k = "armario";
  else if (/bancada|balcao/.test(n)) k = "bancada";
  else if (/rodape/.test(n)) k = "rodape";
  return ICONES_ITEM[k];
}

const ICONE_PINTURA = SVG_AMB('<rect x="4" y="3" width="14" height="6" rx="1.5"/><path d="M18 6h2v5H11v3"/><rect x="9.5" y="14" width="3" height="7" rx="1"/>');
const ICONES_IMOVEL = {
  Apartamento: SVG_AMB('<rect x="5" y="3" width="14" height="18" rx="1.5"/><path d="M9 7h.01M12 7h.01M15 7h.01M9 11h.01M12 11h.01M15 11h.01"/><path d="M10 21v-4h4v4"/>'),
  Casa: SVG_AMB('<path d="M3 11.5 12 4l9 7.5"/><path d="M5.5 10v10h13V10"/><path d="M10 20v-5h4v5"/>'),
  "Sala Comercial": SVG_AMB('<path d="M4 9l1.5-5h13L20 9"/><path d="M4 9a2.7 2.7 0 0 0 5.3 0 2.7 2.7 0 0 0 5.4 0A2.7 2.7 0 0 0 20 9"/><path d="M5 12v8h14v-8"/><path d="M10 20v-4h4v4"/>'),
  Terreno: SVG_AMB('<path d="M4 18 8 7h13l-4 11z"/><path d="M6 12.5h13M12.5 7 10.5 18"/>'),
  Outro: SVG_AMB('<path d="M5 21V4.5A1.5 1.5 0 0 1 6.5 3h11A1.5 1.5 0 0 1 19 4.5V21"/><path d="M3 21h18"/><path d="M15 12.5h.01"/>'),
};

const selectAmbienteNome = document.getElementById("ambiente-nome");
const campoAmbienteNomeOutro = document.getElementById("campo-ambiente-nome-outro");
const inputAmbienteNomeOutro = document.getElementById("ambiente-nome-outro");

selectAmbienteNome.addEventListener("change", () => {
  campoAmbienteNomeOutro.hidden = selectAmbienteNome.value !== "Outros";
  renderizarItensPadrao(selectAmbienteNome.value);
  sincronizarTiposAmbiente();
});

// "Faltou algum item?": o corretor marca os itens da caixa (e/ou escreve um nome) e toca em Adicionar.
const SUGESTOES_ITEM = ["Teto", "Ventilador", "Armários", "Bancada", "Pia", "Box do banheiro", "Vaso sanitário", "Chuveiro", "Rodapé", "Interruptores", "Sifão", "Maçaneta"];
function linhaDoItem(nome) {
  return [...document.querySelectorAll("#itens-ambiente .item-row")].find((l) => (l.dataset.item || "").toLowerCase() === nome.toLowerCase());
}
function itensMarcadosParaAdicionar() {
  return [...document.querySelectorAll("#sugestoes-chips input[type=checkbox]:checked:not(:disabled)")].map((c) => c.dataset.nome);
}
function atualizarBotaoAdicionarItem() {
  const botao = document.getElementById("btn-add-item-extra");
  const extra = document.getElementById("novo-item-nome").value.trim() ? 1 : 0;
  const n = itensMarcadosParaAdicionar().length + extra;
  botao.textContent = n ? `Adicionar (${n})` : "Adicionar";
}
// Itens que já estão na lista aparecem marcados e travados ("Na lista"); os demais ficam livres para marcar.
function atualizarSugestoesItem() {
  const caixa = document.getElementById("sugestoes-chips");
  if (!caixa) return;
  if (!caixa.children.length) {
    caixa.innerHTML = SUGESTOES_ITEM.map((n) => `<label class="chk-item"><input type="checkbox" data-nome="${esc(n)}" /><span class="chk-item__ic" aria-hidden="true">${iconeItem(n)}</span><span class="chk-item__nome">${esc(n)}<small>Já está na lista</small></span><span class="chk-item__box" aria-hidden="true"></span></label>`).join("");
  }
  caixa.querySelectorAll("input[type=checkbox]").forEach((c) => {
    const presente = !!linhaDoItem(c.dataset.nome);
    if (presente) { c.checked = true; c.disabled = true; c.dataset.naLista = "1"; }
    else if (c.dataset.naLista) { c.checked = false; c.disabled = false; delete c.dataset.naLista; }
  });
  atualizarBotaoAdicionarItem();
}
document.getElementById("btn-sugestoes").addEventListener("click", () => {
  const botao = document.getElementById("btn-sugestoes");
  const painel = document.getElementById("sugestoes-chips");
  const abrir = painel.hidden;
  painel.hidden = !abrir;
  botao.setAttribute("aria-expanded", abrir ? "true" : "false");
});
document.getElementById("sugestoes-chips").addEventListener("change", atualizarBotaoAdicionarItem);
document.getElementById("novo-item-nome").addEventListener("input", atualizarBotaoAdicionarItem);

document.getElementById("btn-add-item-extra").addEventListener("click", () => {
  const campoNome = document.getElementById("novo-item-nome");
  const digitado = campoNome.value.trim();
  const nomes = itensMarcadosParaAdicionar();
  if (digitado && !nomes.some((n) => n.toLowerCase() === digitado.toLowerCase())) {
    if (linhaDoItem(digitado)) {
      appAlert(`O item "${digitado}" já está na lista.`);
      return;
    }
    nomes.push(digitado);
  }
  if (!nomes.length) {
    appAlert("Marque um ou mais itens na caixa, ou escreva o nome de um item, e toque em Adicionar.");
    return;
  }
  const container = document.getElementById("itens-ambiente");
  let primeira = null;
  nomes.forEach((nome) => {
    if (linhaDoItem(nome)) return;
    const linha = criarLinhaItem(nome);
    container.appendChild(linha);
    iniciarSelectsDeEstado(linha);
    if (!primeira) primeira = linha;
  });
  campoNome.value = "";
  document.querySelectorAll("#sugestoes-chips input:checked:not(:disabled)").forEach((c) => { c.checked = false; });
  document.getElementById("sugestoes-chips").hidden = true;
  document.getElementById("btn-sugestoes").setAttribute("aria-expanded", "false");
  atualizarSugestoesItem();
  mostrarToast(nomes.length === 1 ? `${nomes[0]} adicionado à lista` : `${nomes.length} itens adicionados à lista`);
  if (primeira) {
    const reduzir = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
    primeira.scrollIntoView({ behavior: reduzir ? "auto" : "smooth", block: "center" });
    primeira.classList.add("item-row--novo-destaque");
    setTimeout(() => primeira.classList.remove("item-row--novo-destaque"), 1800);
  }
  agendarAutosave();
});
new MutationObserver(atualizarSugestoesItem).observe(document.getElementById("itens-ambiente"), { childList: true });
atualizarSugestoesItem();

// Remover um item da lista do ambiente (vale para qualquer item, padrão ou adicionado).
document.getElementById("itens-ambiente").addEventListener("click", (ev) => {
  const botao = ev.target.closest(".item-row__remover");
  if (!botao) return;
  const linha = botao.closest(".item-row");
  if (linha) linha.remove();
  agendarAutosave();
});

function coletarItensDoFormulario() {
  const linhas = document.querySelectorAll("#itens-ambiente .item-row:not(.item-row--novo)");
  const itens = [];
  linhas.forEach((linha) => {
    const select = linha.querySelector("select.select-estado");
    itens.push({
      tipo_item: linha.dataset.item,
      estado_conservacao: select ? select.value : "Bom",
      observacoes: (linha.querySelector(".item-row__obs")?.value || "").trim(),
    });
  });
  return itens;
}

function resetarItensDoFormulario() {
  selectAmbienteNome.value = "Sala";
  campoAmbienteNomeOutro.hidden = true;
  inputAmbienteNomeOutro.value = "";
  renderizarItensPadrao("Sala");
}
