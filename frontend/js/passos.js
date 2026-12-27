// ---------------------- Navegação entre views (Nova vistoria / Histórico) ----------------------

document.querySelectorAll(".navlink[data-view]").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const alvo = btn.dataset.view;
    if (alvo === "hub") {
      const noWizard = !document.getElementById("view-wizard").hidden;
      const concluida = document.querySelector('.stepper__item.is-active')?.dataset.step === "3";
      if (noWizard && !concluida) {
        if (autosalvarTimer) { clearTimeout(autosalvarTimer); autosalvarTimer = null; autosalvarAmbiente(); }
        if (!(await appConfirm("A vistoria fica salva como rascunho: você continua depois em Vistorias salvas." + (FilaFotos.temPendentes() ? " As fotos aguardando envio seguem guardadas no celular e serão enviadas." : ""), { titulo: "Voltar ao menu?", ok: "Voltar ao menu" }))) return;
      }
      mostrarHub();
      return;
    }
    entrarEmTelaInterna(alvo);
    if (alvo === "historico") carregarHistorico(1);
  });
});

// ---------------------- Stepper ----------------------

function irParaPasso(numero) {
  const direcao = numero > passoAtualFluido ? "avancar" : numero < passoAtualFluido ? "voltar" : "trocar";
  const mesmaTela = !document.getElementById("view-wizard").hidden;
  passoAtualFluido = numero;
  comTransicao(mesmaTela ? direcao : "avancar", () => {
    document.querySelectorAll(".step").forEach((el) => (el.hidden = true));
    document.querySelector(`.step[data-step-panel="${numero}"]`).hidden = false;

    document.querySelectorAll(".stepper__item").forEach((el) => {
      const passoItem = parseInt(el.dataset.step, 10);
      el.classList.remove("is-active", "is-done");
      if (passoItem === numero) el.classList.add("is-active");
      else if (passoItem < numero) el.classList.add("is-done");
    });
    sincronizarTipoImovel();
    atualizarListaDocumentos();
    window.scrollTo(0, 0);
  });
}

// ---------------------- Passo 1: tipo do imóvel em caixa de seleção com ícones, documentos, CPF, voltar ----------------------

function sincronizarTipoImovel() {
  const select = document.getElementById("imovel-tipo");
  const lista = document.getElementById("lista-tipo-imovel");
  const botao = document.getElementById("btn-tipo-imovel");
  const valor = document.getElementById("valor-tipo-imovel");
  if (!select || !lista || !botao || !valor) return;
  if (!lista.children.length) {
    Array.from(select.options).forEach((op) => {
      const linha = document.createElement("label");
      linha.className = "chk-item chk-item--radio";
      linha.innerHTML = `<input type="radio" name="tipo-imovel" value="${esc(op.value)}" />
        <span class="chk-item__ic">${ICONES_IMOVEL[op.value] || ICONES_IMOVEL.Outro}</span>
        <span class="chk-item__nome">${esc(op.textContent)}</span>
        <span class="chk-item__box chk-item__box--radio"></span>`;
      linha.querySelector("input").addEventListener("change", () => {
        select.value = op.value;
        sincronizarTipoImovel();
        abrirListaTipoImovel(false); // escolheu: fecha a caixa
        botao.focus();
      });
      lista.appendChild(linha);
    });
    botao.addEventListener("click", () => abrirListaTipoImovel(lista.hidden));
  }
  lista.querySelectorAll("input").forEach((r) => { r.checked = r.value === select.value; });
  const atual = select.options[select.selectedIndex];
  valor.innerHTML = `<span class="chk-item__ic">${ICONES_IMOVEL[select.value] || ICONES_IMOVEL.Outro}</span><span>${esc(atual ? atual.textContent : "")}</span>`;
}

function abrirListaTipoImovel(abrir) {
  const lista = document.getElementById("lista-tipo-imovel");
  const botao = document.getElementById("btn-tipo-imovel");
  lista.hidden = !abrir;
  botao.setAttribute("aria-expanded", abrir ? "true" : "false");
}

function atualizarListaDocumentos() {
  const input = document.getElementById("imovel-documentos");
  const lista = document.getElementById("anexar-lista");
  const titulo = document.getElementById("anexar-titulo");
  const sub = document.getElementById("anexar-sub");
  if (!input || !lista) return;
  const arquivos = Array.from(input.files || []);
  lista.innerHTML = arquivos.map((f) => `<li>${esc(f.name)}</li>`).join("");
  lista.hidden = arquivos.length === 0;
  titulo.textContent = arquivos.length ? `${arquivos.length} arquivo${arquivos.length === 1 ? "" : "s"} para anexar` : "Anexar documentos";
  sub.textContent = arquivos.length ? "Toque para trocar ou adicionar outros" : "RG, CPF e contrato de locação, em foto ou PDF";
}

document.getElementById("btn-anexar-docs").addEventListener("click", () => document.getElementById("imovel-documentos").click());
document.getElementById("imovel-documentos").addEventListener("change", atualizarListaDocumentos);

["imovel-proprietario-cpf", "imovel-inquilino-cpf"].forEach((id) => {
  document.getElementById(id).addEventListener("input", (e) => {
    const d = e.target.value.replace(/\D/g, "").slice(0, 11);
    // só formata enquanto só há números; se a pessoa digitou outra coisa, respeita
    if (/[^\d.\-\s]/.test(e.target.value)) return;
    e.target.value = d.replace(/(\d{3})(\d)/, "$1.$2").replace(/(\d{3})(\d)/, "$1.$2").replace(/(\d{3})(\d{1,2})$/, "$1-$2");
  });
});

document.getElementById("btn-step1-back").addEventListener("click", async () => {
  const preenchido = ["imovel-endereco", "imovel-numero-contrato", "imovel-proprietario", "imovel-inquilino"]
    .some((id) => document.getElementById(id).value.trim());
  if (estado.vistoriaId) { document.querySelector('.navlink[data-view="hub"]').click(); return; }
  if (preenchido && !(await appConfirm("Os dados deste passo ainda não foram salvos.", { titulo: "Voltar ao menu?", ok: "Voltar ao menu" }))) return;
  mostrarHub();
});

// tocar numa etapa já feita volta para ela
document.querySelectorAll(".stepper__item").forEach((el) => {
  el.addEventListener("click", () => {
    const alvo = parseInt(el.dataset.step, 10);
    const final = !document.getElementById("conclusao-conteudo").hidden || !document.getElementById("conclusao-giro").hidden;
    if (!final && alvo < passoAtualFluido) irParaPasso(alvo);
  });
});

// ---------------------- Selects de estado (coloridos) ----------------------

function aplicarCorSelectEstado(select) {
  Object.values(CLASSE_COR_ESTADO).forEach((c) => select.classList.remove(c));
  select.classList.add(CLASSE_COR_ESTADO[select.value] || "cor-otimo");
  select.style.backgroundColor = CORES_ESTADO[select.value] || CORES_ESTADO["Ótimo"];
  sincronizarSegmentado(select);
}

// Botões Ótimo / Bom / Regular / Ruim no lugar do menu suspenso (o select continua por baixo, escondido).
function sincronizarSegmentado(select) {
  let seg = select.nextElementSibling;
  if (!seg || !seg.classList.contains("seg")) {
    seg = document.createElement("div");
    seg.className = "seg" + (select.classList.contains("select-estado--mini") ? " seg--mini" : "");
    seg.setAttribute("role", "radiogroup");
    seg.setAttribute("aria-label", select.getAttribute("aria-label") || "Estado de conservação");
    Array.from(select.options).forEach((op) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "seg__op " + (CLASSE_COR_ESTADO[op.value] || "");
      b.dataset.valor = op.value;
      b.setAttribute("role", "radio");
      b.textContent = op.value;
      b.addEventListener("click", () => {
        if (select.value === op.value) return;
        select.value = op.value;
        select.dispatchEvent(new Event("change", { bubbles: true }));
      });
      seg.appendChild(b);
    });
    select.insertAdjacentElement("afterend", seg);
    select.classList.add("seg-oculto");
    select.tabIndex = -1;
    select.setAttribute("aria-hidden", "true");
  }
  seg.querySelectorAll(".seg__op").forEach((b) => {
    const on = b.dataset.valor === select.value;
    b.classList.toggle("is-on", on);
    b.setAttribute("aria-checked", on ? "true" : "false");
  });
}

function iniciarSelectsDeEstado(escopo = document) {
  escopo.querySelectorAll("select.select-estado").forEach((select) => {
    aplicarCorSelectEstado(select);
    select.addEventListener("change", () => aplicarCorSelectEstado(select));
  });
}

// ---------------------- Passo 1: Dados do imóvel ----------------------

document.getElementById("tipo-vistoria-select").addEventListener("change", async (ev) => {
  estado.tipoVistoria = ev.target.value;
  const campoVinculo = document.getElementById("campo-vistoria-entrada-vinculada");
  campoVinculo.hidden = estado.tipoVistoria !== "Saída";
  if (estado.tipoVistoria === "Saída") {
    await carregarEntradasDisponiveis();
  }
});

async function carregarEntradasDisponiveis() {
  const select = document.getElementById("vistoria-entrada-select");
  select.innerHTML = `<option value="">Selecione a vistoria de entrada deste imóvel/contrato...</option>`;
  try {
    const resp = await fetchAutenticado(`${API_BASE}/api/vistorias/entradas-disponiveis`);
    const entradas = await resp.json();
    entradas.forEach((v) => {
      const data = dataDoServidor(v.data_vistoria).toLocaleDateString("pt-BR");
      const opt = document.createElement("option");
      opt.value = v.id;
      opt.textContent = `#${v.id} — ${v.endereco} (${data}${v.numero_contrato ? ", contrato " + v.numero_contrato : ""})`;
      select.appendChild(opt);
    });
  } catch (e) {
    console.error(e);
  }
}

document.getElementById("btn-step1-next").addEventListener("click", async () => {
  const endereco = document.getElementById("imovel-endereco").value.trim();
  const numeroContrato = document.getElementById("imovel-numero-contrato").value.trim();
  const tipoImovel = document.getElementById("imovel-tipo").value;
  const proprietario = document.getElementById("imovel-proprietario").value.trim();
  const proprietarioCpf = document.getElementById("imovel-proprietario-cpf").value.trim();
  const proprietarioRg = document.getElementById("imovel-proprietario-rg").value.trim();
  const inquilino = document.getElementById("imovel-inquilino").value.trim();
  const inquilinoCpf = document.getElementById("imovel-inquilino-cpf").value.trim();
  const inquilinoRg = document.getElementById("imovel-inquilino-rg").value.trim();
  const observacoes = document.getElementById("imovel-observacoes").value.trim();
  const documentosInput = document.getElementById("imovel-documentos");
  const documentos = documentosInput.files;
  const vistoriaEntradaId = document.getElementById("vistoria-entrada-select").value || null;

  if (!endereco) {
    appAlert("Informe o endereço do imóvel.");
    return;
  }
  if (estado.tipoVistoria === "Saída" && !vistoriaEntradaId) {
    const continuar = await appConfirm("Nenhuma vistoria de entrada foi vinculada. Deseja continuar mesmo assim?", { ok: "Continuar" });
    if (!continuar) return;
  }

  const pararProgresso = iniciarProgresso(document.getElementById("btn-step1-next"), "Salvando…");
  try {
    const jaExiste = !!estado.vistoriaId; // voltou ao passo 1 (ou retomou): atualiza em vez de criar outra
    const resp = await fetchAutenticado(jaExiste ? `${API_BASE}/api/vistorias/${estado.vistoriaId}` : `${API_BASE}/api/vistorias`, {
      method: jaExiste ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        tipo_vistoria: estado.tipoVistoria,
        numero_contrato: numeroContrato,
        vistoria_entrada_id: vistoriaEntradaId ? parseInt(vistoriaEntradaId, 10) : null,
        endereco,
        tipo_imovel: tipoImovel,
        proprietario,
        proprietario_cpf: proprietarioCpf,
        proprietario_rg: proprietarioRg,
        inquilino,
        inquilino_cpf: inquilinoCpf,
        inquilino_rg: inquilinoRg,
        observacoes_gerais: observacoes,
      }),
    });
    if (!resp.ok) {
      const erro = await resp.json().catch(() => ({}));
      throw new Error(erro.detail || "Falha ao salvar a vistoria");
    }
    const vistoria = await resp.json();
    estado.vistoriaId = vistoria.id;

    for (const arquivo of documentos) {
      const formData = new FormData();
      formData.append("arquivo", arquivo);
      await fetchAutenticado(`${API_BASE}/api/vistorias/${vistoria.id}/documentos?tipo_documento=${encodeURIComponent(arquivo.name)}`, {
        method: "POST",
        body: formData,
      });
    }

    irParaPasso(2);
  } catch (e) {
    if (e.message !== "Não autenticado") {
      appAlert(e instanceof TypeError ? "Sem conexão agora. Seus dados continuam na tela — toque em Continuar quando o sinal voltar." : `Não foi possível salvar a vistoria. ${e.message || ""}`);
    }
    console.error(e);
  } finally {
    pararProgresso();
  }
});

// ---------------------- Passo 2: Ambientes ----------------------

function criarLinhaItem(nomeItem, estadoInicial = "Ótimo", observacaoInicial = "") {
  const linha = document.createElement("div");
  linha.className = "item-row";
  linha.dataset.item = nomeItem;
  linha.innerHTML = `
    <span class="item-row__label"><i class="item-ic" aria-hidden="true">${iconeItem(nomeItem)}</i><span>${esc(nomeItem)}</span></span>
    <select class="select-estado select-estado--mini">
      <option value="Ótimo">Ótimo</option>
      <option value="Bom">Bom</option>
      <option value="Regular">Regular</option>
      <option value="Ruim">Ruim</option>
    </select>
    <button type="button" class="item-row__remover" aria-label="Remover item ${esc(nomeItem)}" title="Remover item">&times;</button>
    <input type="text" class="item-row__obs" maxlength="300" placeholder="Observação (opcional)" aria-label="Observação sobre ${esc(nomeItem)}" />
  `;
  linha.querySelector("select").value = estadoInicial;
  linha.querySelector(".item-row__obs").value = observacaoInicial;
  return linha;
}

function renderizarItensPadrao(tipoAmbiente) {
  sincronizarTiposAmbiente();
  const container = document.getElementById("itens-ambiente");

  container.querySelectorAll(".item-row:not(.item-row--novo)").forEach((linha) => linha.remove());

  const itensPadrao = ITENS_POR_TIPO_AMBIENTE[tipoAmbiente] || ITENS_PADRAO_LISTA;
  itensPadrao.forEach((nomeItem) => {
    const linha = criarLinhaItem(nomeItem);
    container.appendChild(linha);
  });

  iniciarSelectsDeEstado(container);
}
