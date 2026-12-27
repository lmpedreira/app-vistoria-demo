// ---------------------- Pintura nova (Sim/Não por ambiente) ----------------------

document.querySelectorAll("#pintura-nova-toggle .chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    document.querySelectorAll("#pintura-nova-toggle .chip").forEach((c) => c.classList.remove("is-active"));
    chip.classList.add("is-active");
  });
});

function obterPinturaNovaSelecionada() {
  const ativo = document.querySelector("#pintura-nova-toggle .chip.is-active");
  return ativo ? ativo.dataset.value : "Não";
}

function definirPinturaNovaSelecionada(valor) {
  document.querySelectorAll("#pintura-nova-toggle .chip").forEach((c) => {
    c.classList.toggle("is-active", c.dataset.value === valor);
  });
}

function montarCorpoAmbiente() {
  const nome = selectAmbienteNome.value === "Outros"
    ? (inputAmbienteNomeOutro.value.trim() || "Outros")
    : selectAmbienteNome.value;
  return {
    nome,
    estado_conservacao: document.getElementById("estado-geral-select").value,
    pintura_nova: obterPinturaNovaSelecionada(),
    observacoes: document.getElementById("ambiente-observacoes").value.trim(),
    itens: coletarItensDoFormulario(),
  };
}

async function aoEscolherFotos(ev) {
  const novosArquivos = Array.from(ev.target.files || []);
  ev.target.value = "";

  if (novosArquivos.length === 0) return;
  if (!estado.vistoriaId) {
    appAlert("Preencha os dados do imóvel (passo 1) antes de adicionar fotos.");
    return;
  }

  const vagasRestantes = MAX_FOTOS_POR_AMBIENTE - fotosAtuais.length;
  if (novosArquivos.length > vagasRestantes) {
    appAlert(`Só cabem mais ${vagasRestantes} foto(s) neste ambiente (limite de ${MAX_FOTOS_POR_AMBIENTE}).`);
  }
  const arquivosParaEnviar = novosArquivos.slice(0, Math.max(vagasRestantes, 0));

  for (const original of arquivosParaEnviar) {
    const arquivo = await reduzirImagem(original);
    const idCliente = await FilaFotos.adicionar({
      arquivo,
      vistoriaId: estado.vistoriaId,
      grupo: grupoAtual,
      ambienteId: ambienteAtualId,
      ambiente: montarCorpoAmbiente(),
    });
    fotosAtuais.push({ id: null, idCliente, urlLocal: URL.createObjectURL(arquivo), pendente: true });
    await renderizarFotosPreview();
  }
}

// Quando a fila termina de enviar algo, atualiza a tela (mesmo que o corretor já tenha seguido adiante).
FilaFotos.aoEnviarFoto(({ idCliente, fotoId, ambienteId, descartada }) => {
  const atualizarEm = (lista) => {
    const f = lista.find((x) => x.idCliente === idCliente);
    if (!f) return false;
    if (descartada) return "descartar";
    f.id = fotoId;
    f.pendente = false;
    return true;
  };
  const atuais = atualizarEm(fotosAtuais);
  if (atuais === "descartar") {
    fotosAtuais = fotosAtuais.filter((x) => x.idCliente !== idCliente);
  }
  let naLista = false;
  estado.ambientes.forEach((amb) => {
    const r = atualizarEm(amb.fotos || []);
    if (r === "descartar") amb.fotos = amb.fotos.filter((x) => x.idCliente !== idCliente);
    if (r) naLista = true;
    if (!r && !descartada && amb.id === ambienteId && !(amb.fotos || []).some((x) => x.id === fotoId)) {
      amb.fotos = [...(amb.fotos || []), { id: fotoId, urlLocal: null }];
      naLista = true;
    }
  });
  if (atuais) renderizarFotosPreview();
  if (naLista || atuais) renderizarListaAmbientes();
});

// Ambiente criado pela fila (a primeira foto foi tirada antes de salvar o ambiente).
FilaFotos.aoCriarAmbiente(({ grupo, ambiente }) => {
  if (grupo === grupoAtual && !ambienteAtualId) {
    ambienteAtualId = ambiente.id;
    editandoAmbienteExistente = true; // já existe no servidor: "Adicionar" passa a atualizar, sem duplicar
    atualizarListaComAmbiente(ambiente, fotosAtuais.slice());
  } else if (!estado.ambientes.some((a) => a.id === ambiente.id)) {
    atualizarListaComAmbiente(ambiente, []);
  }
});

function paraEntradaDeLista(amb, fotos) {
  return {
    id: amb.id,
    nome: amb.nome,
    estadoConservacao: amb.estado_conservacao,
    pinturaNova: amb.pintura_nova,
    observacoes: amb.observacoes,
    itens: amb.itens,
    fotos,
  };
}

function atualizarListaComAmbiente(amb, fotos) {
  const entrada = paraEntradaDeLista(amb, fotos);
  const i = estado.ambientes.findIndex((a) => a.id === amb.id);
  if (i >= 0) estado.ambientes[i] = entrada;
  else estado.ambientes.push(entrada);
  renderizarListaAmbientes();
}

document.getElementById("ambiente-fotos").addEventListener("change", aoEscolherFotos);
document.getElementById("ambiente-fotos-galeria").addEventListener("change", aoEscolherFotos);
document.getElementById("btn-tirar-foto").addEventListener("click", () => document.getElementById("ambiente-fotos").click());
document.getElementById("btn-galeria").addEventListener("click", () => document.getElementById("ambiente-fotos-galeria").click());

// ---------------------- Salvamento automático do ambiente em edição ----------------------

let autosalvarTimer = null;
let autosalvando = false;
let autosalvarSujo = false;

function indicarAutosave(texto, classe) {
  const el = document.getElementById("autosave-status");
  if (!el) return;
  el.textContent = texto || "";
  el.className = "autosave-status " + (classe || "");
  el.hidden = !texto;
}

function agendarAutosave() {
  if (!estado.vistoriaId) return;
  clearTimeout(autosalvarTimer);
  autosalvarTimer = setTimeout(() => {
    autosalvarTimer = null;
    autosalvarAmbiente();
  }, 1500);
  indicarAutosave("Alterações ainda não salvas…", "is-pendente");
}

async function esperarAutosave() {
  while (autosalvando) await new Promise((r) => setTimeout(r, 120));
}

async function autosalvarAmbiente() {
  if (autosalvando) {
    autosalvarSujo = true;
    return;
  }
  if (!estado.vistoriaId || document.getElementById("view-wizard").hidden) return;
  const corpo = montarCorpoAmbiente();
  if (!corpo.nome) return;

  autosalvando = true;
  indicarAutosave("Salvando…", "is-salvando");
  try {
    let resp;
    if (ambienteAtualId) {
      resp = await fetchAutenticado(`${API_BASE}/api/ambientes/${ambienteAtualId}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(corpo),
      });
    } else {
      resp = await fetchAutenticado(`${API_BASE}/api/vistorias/${estado.vistoriaId}/ambientes`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...corpo, id_cliente: grupoAtual }),
      });
    }
    if (!resp.ok) throw new Error("falha");
    const amb = await resp.json();
    if (!ambienteAtualId) {
      ambienteAtualId = amb.id;
      editandoAmbienteExistente = true; // já existe: "Adicionar" só atualiza
      FilaFotos.vincularGrupo(grupoAtual, amb.id);
    }
    atualizarListaComAmbiente(amb, fotosAtuais.slice());
    const hora = new Date().toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
    indicarAutosave(`Salvo automaticamente às ${hora}`, "is-salvo");
  } catch (e) {
    if (e.message === "Não autenticado") {
      indicarAutosave("");
    } else {
      indicarAutosave(
        navigator.onLine
          ? "Não deu para salvar agora. Seus dados continuam na tela — toque em Adicionar ambiente."
          : "Sem conexão. Seus dados continuam na tela; salvaremos quando o sinal voltar.",
        "is-erro"
      );
      autosalvarSujo = true; // tenta de novo na próxima oportunidade
      setTimeout(() => { if (autosalvarSujo && !autosalvarTimer) { autosalvarSujo = false; agendarAutosave(); } }, 20000);
      autosalvando = false;
      return;
    }
  } finally {
    autosalvando = false;
  }
  if (autosalvarSujo) {
    autosalvarSujo = false;
    agendarAutosave();
  }
}

(function ligarAutosave() {
  const caixa = document.getElementById("titulo-form-ambiente").closest(".subcard");
  const ignorar = (el) => el.type === "file" || el.id === "novo-item-nome";
  ["input", "change"].forEach((tipo) =>
    caixa.addEventListener(tipo, (ev) => {
      if (ignorar(ev.target)) return;
      agendarAutosave();
    })
  );
  caixa.addEventListener("click", (ev) => {
    if (ev.target.closest("#pintura-nova-toggle .chip") || ev.target.closest("#btn-add-item-extra")) agendarAutosave();
  });
})();

window.addEventListener("beforeunload", (ev) => {
  if (autosalvarTimer || autosalvando || FilaFotos.temPendentes()) {
    ev.preventDefault();
    ev.returnValue = "";
  }
});

// ---------------------- Criar / editar / cancelar ambiente ----------------------

function entrarModoNovoAmbiente() {
  ambienteAtualId = null;
  grupoAtual = novoId();
  clearTimeout(autosalvarTimer);
  autosalvarTimer = null;
  indicarAutosave("");
  editandoAmbienteExistente = false;
  fotosAtuais = [];
  renderizarFotosPreview();
  document.getElementById("ambiente-fotos").value = "";
  document.getElementById("ambiente-observacoes").value = "";
  document.getElementById("estado-geral-select").value = "Ótimo";
  aplicarCorSelectEstado(document.getElementById("estado-geral-select"));
  definirPinturaNovaSelecionada("Não");
  resetarItensDoFormulario();
  document.getElementById("titulo-form-ambiente").textContent = "Adicionar ambiente";
  document.getElementById("aviso-edicao-ambiente").hidden = true;
  document.getElementById("btn-cancelar-edicao-ambiente").hidden = true;
  document.getElementById("btn-add-ambiente").textContent = "+ Adicionar ambiente";
}

async function carregarAmbienteParaEdicao(amb) {
  clearTimeout(autosalvarTimer);
  autosalvarTimer = null;
  indicarAutosave("");
  ambienteAtualId = amb.id;
  grupoAtual = "amb" + amb.id;
  editandoAmbienteExistente = true;

  const tiposFixos = ["Sala", "Quarto", "Cozinha", "Banheiro", "Área de Serviço"];
  if (tiposFixos.includes(amb.nome)) {
    selectAmbienteNome.value = amb.nome;
    campoAmbienteNomeOutro.hidden = true;
    inputAmbienteNomeOutro.value = "";
  } else {
    selectAmbienteNome.value = "Outros";
    campoAmbienteNomeOutro.hidden = false;
    inputAmbienteNomeOutro.value = amb.nome;
  }

  renderizarItensPadrao(selectAmbienteNome.value);
  (amb.itens || []).forEach((itemSalvo) => {
    let linha = document.querySelector(`#itens-ambiente .item-row[data-item="${CSS.escape(itemSalvo.tipo_item)}"]`);
    if (!linha) {
      linha = criarLinhaItem(itemSalvo.tipo_item);
      document.getElementById("itens-ambiente").appendChild(linha);
      iniciarSelectsDeEstado(linha);
    }
    const select = linha.querySelector("select.select-estado");
    select.value = itemSalvo.estado_conservacao;
    aplicarCorSelectEstado(select);
    const campoObs = linha.querySelector(".item-row__obs");
    if (campoObs) campoObs.value = itemSalvo.observacoes || "";
  });

  document.getElementById("estado-geral-select").value = amb.estadoConservacao || "Ótimo";
  aplicarCorSelectEstado(document.getElementById("estado-geral-select"));
  definirPinturaNovaSelecionada(amb.pinturaNova || "Não");
  document.getElementById("ambiente-observacoes").value = amb.observacoes || "";

  fotosAtuais = (amb.fotos || []).slice();
  await renderizarFotosPreview();

  document.getElementById("titulo-form-ambiente").textContent = `Editando: ${amb.nome}`;
  document.getElementById("aviso-edicao-ambiente").hidden = false;
  document.getElementById("btn-cancelar-edicao-ambiente").hidden = false;
  document.getElementById("btn-add-ambiente").textContent = "Salvar alterações";

  document.querySelector(".subcard").scrollIntoView({ behavior: "smooth", block: "start" });
}

document.getElementById("btn-cancelar-edicao-ambiente").addEventListener("click", () => {
  entrarModoNovoAmbiente();
});

// Confirmação rápida no pé da tela (some sozinha). Usada ao salvar ambientes.
let temporizadorToast = null;
function mostrarToast(texto) {
  let el = document.getElementById("toast-app");
  if (!el) {
    el = document.createElement("div");
    el.id = "toast-app";
    el.className = "toast-app";
    el.setAttribute("role", "status");
    el.setAttribute("aria-live", "polite");
    document.body.appendChild(el);
  }
  el.innerHTML = `<span class="toast-app__icone" aria-hidden="true">✓</span><span></span>`;
  el.lastElementChild.textContent = texto;
  el.classList.remove("toast-app--visivel");
  void el.offsetWidth; // reinicia a animação se houver dois avisos seguidos
  el.classList.add("toast-app--visivel");
  clearTimeout(temporizadorToast);
  temporizadorToast = setTimeout(() => el.classList.remove("toast-app--visivel"), 2600);
  if (navigator.vibrate) { try { navigator.vibrate(15); } catch (_) {} }
}

document.getElementById("btn-add-ambiente").addEventListener("click", async () => {
  const nome = selectAmbienteNome.value === "Outros"
    ? inputAmbienteNomeOutro.value.trim()
    : selectAmbienteNome.value;
  const observacoes = document.getElementById("ambiente-observacoes").value.trim();
  const itens = coletarItensDoFormulario();
  const estadoGeral = document.getElementById("estado-geral-select").value;

  if (!nome) {
    appAlert("Dê um nome ao ambiente (ex: Sala, Cozinha...).");
    return;
  }

  const corpo = { nome, estado_conservacao: estadoGeral, pintura_nova: obterPinturaNovaSelecionada(), observacoes, itens };

  const pararProgresso = iniciarProgresso(document.getElementById("btn-add-ambiente"), "Salvando…");
  try {
    clearTimeout(autosalvarTimer);
    autosalvarTimer = null;
    await esperarAutosave();
    let ambienteSalvo;
    if (ambienteAtualId) {
      const resp = await fetchAutenticado(`${API_BASE}/api/ambientes/${ambienteAtualId}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(corpo),
      });
      if (!resp.ok) throw new Error("Falha ao salvar alterações do ambiente");
      ambienteSalvo = await resp.json();
    } else {
      const resp = await fetchAutenticado(`${API_BASE}/api/vistorias/${estado.vistoriaId}/ambientes`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...corpo, id_cliente: grupoAtual }),
      });
      if (!resp.ok) throw new Error("Falha ao adicionar ambiente");
      ambienteSalvo = await resp.json();
      FilaFotos.vincularGrupo(grupoAtual, ambienteSalvo.id);
    }

    const dadosParaLista = {
      id: ambienteSalvo.id,
      nome: ambienteSalvo.nome,
      estadoConservacao: ambienteSalvo.estado_conservacao,
      pinturaNova: ambienteSalvo.pintura_nova,
      observacoes: ambienteSalvo.observacoes,
      itens: ambienteSalvo.itens,
      fotos: fotosAtuais.slice(),
    };

    if (editandoAmbienteExistente) {
      const indice = estado.ambientes.findIndex((a) => a.id === ambienteSalvo.id);
      if (indice >= 0) estado.ambientes[indice] = dadosParaLista;
      else estado.ambientes.push(dadosParaLista);
    } else {
      estado.ambientes.push(dadosParaLista);
    }

    const foiEdicao = editandoAmbienteExistente;
    renderizarListaAmbientes();
    entrarModoNovoAmbiente();
    mostrarToast(foiEdicao ? "Alterações do ambiente salvas" : "Ambiente adicionado com sucesso");
  } catch (e) {
    if (e.message !== "Não autenticado") {
      const semSinal = e instanceof TypeError || !navigator.onLine;
      appAlert(semSinal
        ? "Sem conexão agora. O que você preencheu continua na tela — toque em Adicionar de novo quando o sinal voltar."
        : "Não foi possível salvar o ambiente.");
    }
    console.error(e);
  } finally {
    pararProgresso();
  }
});

// Resumo acima da lista: quantos ambientes e fotos já foram registrados e quais ainda estão sem foto.
function atualizarResumoAmbientes() {
  const el = document.getElementById("resumo-ambientes");
  if (!el) return;
  const total = estado.ambientes.length;
  if (!total) { el.hidden = true; return; }
  const fotos = estado.ambientes.reduce((n, a) => n + (a.fotos || []).length, 0);
  const semFoto = estado.ambientes.filter((a) => !(a.fotos || []).length).length;
  const partes = [`<b>${total}</b> ${total === 1 ? "ambiente" : "ambientes"}`, `<b>${fotos}</b> ${fotos === 1 ? "foto" : "fotos"}`];
  el.innerHTML = partes.join('<span aria-hidden="true"> · </span>')
    + (semFoto ? `<span class="resumo-amb__alerta">${semFoto} sem foto</span>` : `<span class="resumo-amb__ok">Todos com foto</span>`);
  el.hidden = false;
}

function renderizarListaAmbientes() {
  const container = document.getElementById("lista-ambientes");
  container.innerHTML = "";
  atualizarResumoAmbientes();
  estado.ambientes.forEach((amb) => {
    const item = document.createElement("div");
    item.className = "ambiente-item" + ((amb.fotos || []).length ? "" : " ambiente-item--sem-foto");

    const tagsItens = (amb.itens || [])
      .map((it) => `<span class="mini-tag" style="background:${CORES_ESTADO[it.estado_conservacao]}">${esc(it.tipo_item)}: ${esc(it.estado_conservacao)}</span>`)
      .join("");

    const corPintura = amb.pinturaNova === "Sim" ? "#2E7D32" : "#B3261E";

    item.innerHTML = `
      <span class="ambiente-item__nome"><i class="amb-ic" aria-hidden="true">${iconeAmbiente(amb.nome)}</i>${esc(amb.nome)}</span>
      <span class="ambiente-item__estado" style="background:${CORES_ESTADO[amb.estadoConservacao]}">${amb.estadoConservacao}</span>
      <span class="ambiente-item__estado ambiente-item__estado--ic" style="background:${corPintura}">${ICONE_PINTURA}Pintura nova: ${amb.pinturaNova || "Não"}</span>
      <span class="ambiente-item__fotos">${(amb.fotos || []).length} foto(s)</span>
      <div class="ambiente-item__acoes">
        <button type="button" class="btn-link-acao btn-link-acao--editar">Editar</button>
        <button type="button" class="btn-link-acao btn-link-acao--excluir">Excluir</button>
      </div>
      <div class="ambiente-item__itens">${tagsItens}</div>
    `;
    item.querySelector(".btn-link-acao--editar").addEventListener("click", () => carregarAmbienteParaEdicao(amb));
    item.querySelector(".btn-link-acao--excluir").addEventListener("click", async () => {
      if (!(await appConfirm(`Excluir o ambiente "${amb.nome}"? Essa ação não pode ser desfeita.`, { titulo: "Excluir ambiente", ok: "Excluir", perigo: true }))) return;
      try {
        const resp = await fetchAutenticado(`${API_BASE}/api/ambientes/${amb.id}`, { method: "DELETE" });
        if (!resp.ok) throw new Error("falha");
      } catch (e) {
        if (e.message !== "Não autenticado") appAlert("Não foi possível excluir o ambiente agora. Verifique a conexão e tente de novo.");
        return;
      }
      estado.ambientes = estado.ambientes.filter((a) => a.id !== amb.id);
      if (ambienteAtualId === amb.id) entrarModoNovoAmbiente();
      renderizarListaAmbientes();
    });
    container.appendChild(item);
  });
}

document.getElementById("btn-step2-back").addEventListener("click", () => irParaPasso(1));

// Passo 2 -> 3: garante que o ambiente em edição foi salvo e que as fotos subiram.
document.getElementById("btn-step2-next").addEventListener("click", async () => {
  if (autosalvarTimer) {
    clearTimeout(autosalvarTimer);
    autosalvarTimer = null;
    await autosalvarAmbiente();
  }
  await esperarAutosave();
  await FilaFotos.enviarPendentes();
  const aguardando = await FilaFotos.contar(estado.vistoriaId);
  if (aguardando > 0) {
    appAlert(`Ainda há ${aguardando} foto(s) aguardando envio. Mantenha o app aberto com sinal (ele envia sozinho) e toque em Continuar de novo.`);
    return;
  }
  mostrarRevisaoConclusao();
});

function mostrarRevisaoConclusao() {
  cancelarCarimbo();
  document.getElementById("conclusao-revisao").hidden = false;
  document.getElementById("conclusao-giro").hidden = true;
  document.getElementById("conclusao-conteudo").hidden = true;
  const ambs = estado.ambientes || [];
  const nItens = ambs.reduce((t, a) => t + ((a.itens || []).length), 0);
  const nFotos = ambs.reduce((t, a) => t + ((a.fotos || []).length), 0);
  const nRuins = ambs.reduce((t, a) => t + (a.estado_conservacao === "Ruim" ? 1 : 0)
    + (a.itens || []).filter((i) => i.estado_conservacao === "Ruim").length, 0);
  document.getElementById("revisao-resumo").textContent = "Confira o resumo, escreva as observações gerais e finalize.";
  document.getElementById("rev-stats").innerHTML = `
    <div class="rev-stat"><b>${ambs.length}</b><small>ambiente${ambs.length === 1 ? "" : "s"}</small></div>
    <div class="rev-stat"><b>${nItens}</b><small>iten${nItens === 1 ? "" : "s"}</small></div>
    <div class="rev-stat"><b>${nFotos}</b><small>foto${nFotos === 1 ? "" : "s"}</small></div>
    <div class="rev-stat ${nRuins ? "rev-stat--alerta" : ""}"><b>${nRuins}</b><small>em estado ruim</small></div>`;
  irParaPasso(3);
}

document.getElementById("btn-step3-back").addEventListener("click", () => irParaPasso(2));

document.getElementById("btn-finalizar-vistoria").addEventListener("click", async () => {
  if (estado.ambientes.length === 0) {
    const continuar = await appConfirm("Nenhum ambiente foi adicionado. Deseja finalizar mesmo assim?", { ok: "Finalizar" });
    if (!continuar) return;
  }

  const pararProgresso = iniciarProgresso(document.getElementById("btn-finalizar-vistoria"), "Gerando laudo…");
  try {
    await salvarObservacoes();
    const resp = await fetchAutenticado(`${API_BASE}/api/vistorias/${estado.vistoriaId}/finalizar`, { method: "POST" });
    if (!resp.ok) {
      let detalhe = "";
      try { detalhe = (await resp.json()).detail || ""; } catch (_) {}
      throw new Error(detalhe || "Falha ao finalizar vistoria");
    }

    document.getElementById("resumo-final").textContent = "O laudo em PDF já está pronto para baixar.";
    preencherRecibo();

    // O PDF só é entregue com login, então baixamos como arquivo e damos um link local ao botão.
    const linkPdf = document.getElementById("btn-baixar-pdf");
    const respPdf = await fetchAutenticado(`${API_BASE}/api/vistorias/${estado.vistoriaId}/pdf`);
    const blobPdf = await respPdf.blob();
    linkPdf.href = URL.createObjectURL(blobPdf);
    linkPdf.download = `laudo_vistoria_${estado.vistoriaId}.pdf`;

    document.getElementById("conclusao-revisao").hidden = true;
    irParaPasso(3);
    animarConclusao();
  } catch (e) {
    if (e.message !== "Não autenticado") {
      const detalhe = e.message && !/^Falha ao finalizar/.test(e.message) && e.message.length < 220 ? `\n\n${e.message}` : "";
      appAlert("Não foi possível finalizar a vistoria e gerar o PDF." + detalhe);
    }
    console.error(e);
  } finally {
    pararProgresso();
  }
});

function protocoloDaVistoria(id) {
  return `VN-${new Date().getFullYear()}-${String(id).padStart(5, "0")}`;
}

function preencherRecibo() {
  const agora = new Date();
  const dados = [
    ["Protocolo", protocoloDaVistoria(estado.vistoriaId), "recibo__proto"],
    ["Tipo", estado.tipoVistoria === "Saída" ? "Vistoria de saída" : "Vistoria de entrada"],
    ["Imóvel", (document.getElementById("imovel-endereco").value || "").trim() || "—"],
    ["Ambientes", String((estado.ambientes || []).length)],
    ["Concluída em", agora.toLocaleDateString("pt-BR") + " às " + agora.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })],
  ];
  document.getElementById("recibo").innerHTML = dados
    .map(([k, v, c]) => `<div class="recibo__lin ${c || ""}"><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`)
    .join("");
}
