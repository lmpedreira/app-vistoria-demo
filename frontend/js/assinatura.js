// ---------------------- Assinatura eletrônica (plataforma de assinatura) ----------------------

let assinVistoriaId = null;
let assinTimer = null;

function dataUtc(texto) {
  if (!texto) return null;
  return new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(texto) ? texto : texto + "Z");
}
function dataCurta(texto) {
  const d = dataUtc(texto);
  return d ? d.toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "";
}

function fecharAssinatura() {
  clearInterval(assinTimer);
  assinTimer = null;
  document.getElementById("modal-assinatura").hidden = true;
  assinVistoriaId = null;
  if (!document.getElementById("view-historico").hidden) carregarHistorico(paginaHistoricoAtual);
}
document.getElementById("assin-fechar").addEventListener("click", fecharAssinatura);
document.getElementById("modal-assinatura").addEventListener("click", (ev) => {
  if (ev.target.id === "modal-assinatura") fecharAssinatura();
});
document.addEventListener("keydown", (ev) => {
  if (ev.key === "Escape" && !document.getElementById("modal-assinatura").hidden) fecharAssinatura();
});
document.getElementById("btn-abrir-assinatura").addEventListener("click", () => {
  if (estado.vistoriaId) abrirAssinatura(estado.vistoriaId);
});

async function abrirAssinatura(vistoriaId) {
  assinVistoriaId = vistoriaId;
  const corpo = document.getElementById("assin-corpo");
  corpo.innerHTML = `<p class="assin__msg">Carregando…</p>`;
  document.getElementById("modal-assinatura").hidden = false;
  clearInterval(assinTimer);
  try {
    const [rSit, rVist, rPed] = await Promise.all([
      fetchAutenticado(`${API_BASE}/api/assinatura/situacao`),
      fetchAutenticado(`${API_BASE}/api/vistorias/${vistoriaId}`),
      fetchAutenticado(`${API_BASE}/api/vistorias/${vistoriaId}/assinatura?atualizar=true`),
    ]);
    const situacao = await rSit.json();
    const vistoria = await rVist.json();
    const dadosPed = rPed.ok ? await rPed.json() : { pedido: null, erro: (await rPed.json().catch(() => ({}))).detail };
    if (assinVistoriaId !== vistoriaId) return;
    if (dadosPed.pedido) {
      renderizarPedidoAssinatura(dadosPed.pedido, dadosPed.erro);
      assinTentativasPreparo = 0;
      if (dadosPed.pedido.status === "Aguardando" || (dadosPed.pedido.status === "Concluído" && !dadosPed.pedido.arquivo_assinado_disponivel)) {
        assinTimer = setInterval(atualizarAssinatura, 20000);
      }
    } else if (!situacao.configurado) {
      corpo.innerHTML = `<p class="assin__msg">A assinatura eletrônica ainda não foi ativada neste app. Peça ao administrador para concluir a configuração.</p>
        <button type="button" class="btn" id="assin-ok">Fechar</button>`;
      document.getElementById("assin-ok").addEventListener("click", fecharAssinatura);
    } else if (vistoria.status !== "Concluída") {
      corpo.innerHTML = `<p class="assin__msg">Finalize a vistoria para gerar o laudo antes de enviar para assinatura.</p>`;
    } else {
      renderizarFormAssinatura(vistoria, situacao);
    }
  } catch (e) {
    if (e.message !== "Não autenticado") {
      corpo.innerHTML = `<p class="assin__msg">Não foi possível carregar a assinatura. Verifique a conexão e tente de novo.</p>`;
    }
    console.error(e);
  }
}

// Quem assina como "Corretor" é a imobiliária: o nome no documento é sempre este.
const NOME_ASSINATURA_IMOBILIARIA = "Imobiliária Exemplo";

function renderizarFormAssinatura(vistoria, situacao) {
  const corpo = document.getElementById("assin-corpo");
  const eu = corretorAtual || {};
  const pessoas = [
    { papel: "Proprietário", nome: vistoria.proprietario || "", email: "", marcado: !!vistoria.proprietario },
    { papel: "Inquilino", nome: vistoria.inquilino || "", email: "", marcado: !!vistoria.inquilino },
    { papel: "Corretor", nome: NOME_ASSINATURA_IMOBILIARIA, email: eu.email || "", marcado: true, nomeFixo: true },
  ];
  corpo.innerHTML = `
    ${situacao.teste ? `<p class="assin__teste"><b>Modo de teste.</b> Este envio não tem validade jurídica e some em poucos dias.</p>` : ""}
    <p class="assin__sub">Cada pessoa recebe um e-mail com o link para assinar pelo celular. Para assinar agora, na sua frente, marque "Assinar neste aparelho".</p>
    <form id="assin-form" novalidate>
      ${pessoas.map((p, i) => `
        <fieldset class="assin__pessoa" data-papel="${esc(p.papel)}">
          <label class="assin__inc"><input type="checkbox" name="inc" ${p.marcado ? "checked" : ""} /> <b>${esc(p.papel)}</b></label>
          <div class="assin__campos" ${p.marcado ? "" : "hidden"}>
            <label class="field"><span>${p.nomeFixo ? "Assina em nome de" : "Nome completo"}</span><input type="text" name="nome" maxlength="150" value="${esc(p.nome)}" autocomplete="off" ${p.nomeFixo ? "readonly" : ""} /></label>
            <label class="field" data-campo-email><span>E-mail</span><input type="email" name="email" maxlength="150" value="${esc(p.email)}" inputmode="email" autocomplete="off" placeholder="nome@exemplo.com" /></label>
            ${situacao.presencial === false ? "" : `<label class="assin__inc assin__inc--pres"><input type="checkbox" name="presencial" /> Assinar neste aparelho (sem e-mail)</label>`}
          </div>
        </fieldset>`).join("")}
      <p class="login-error" id="assin-erro" role="alert" hidden></p>
      <div class="modal-acoes">
        <button type="button" class="btn" id="assin-cancelar">Voltar</button>
        <button type="submit" class="btn btn--primary" id="assin-enviar">Enviar para assinatura</button>
      </div>
    </form>`;
  const form = document.getElementById("assin-form");
  form.querySelectorAll(".assin__pessoa").forEach((box) => {
    const inc = box.querySelector('[name="inc"]');
    const campos = box.querySelector(".assin__campos");
    const pres = box.querySelector('[name="presencial"]');
    const campoEmail = box.querySelector("[data-campo-email]");
    inc.addEventListener("change", () => { campos.hidden = !inc.checked; });
    if (pres) pres.addEventListener("change", () => { campoEmail.hidden = pres.checked; });
  });
  document.getElementById("assin-cancelar").addEventListener("click", fecharAssinatura);
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const erro = document.getElementById("assin-erro");
    const sigs = [];
    for (const box of form.querySelectorAll(".assin__pessoa")) {
      if (!box.querySelector('[name="inc"]').checked) continue;
      const papel = box.dataset.papel;
      const nome = box.querySelector('[name="nome"]').value.trim();
      const email = box.querySelector('[name="email"]').value.trim();
      const presencial = !!(box.querySelector('[name="presencial"]') || {}).checked;
      if (!nome) { erro.textContent = `Informe o nome de quem assina como ${papel}.`; erro.hidden = false; return; }
      if (!presencial && !/^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/.test(email)) { erro.textContent = `Informe um e-mail válido para ${papel}.`; erro.hidden = false; return; }
      sigs.push({ papel, nome, email: presencial ? "" : email, presencial });
    }
    if (!sigs.length) { erro.textContent = "Marque pelo menos uma pessoa para assinar."; erro.hidden = false; return; }
    erro.hidden = true;
    const btn = document.getElementById("assin-enviar");
    btn.disabled = true;
    btn.textContent = "Enviando…";
    try {
      const resp = await fetchAutenticado(`${API_BASE}/api/vistorias/${assinVistoriaId}/assinatura`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ signatarios: sigs }),
      });
      const dados = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        erro.textContent = typeof dados.detail === "string" ? dados.detail : "Não foi possível enviar para assinatura.";
        erro.hidden = false;
        return;
      }
      renderizarPedidoAssinatura(dados);
      clearInterval(assinTimer);
      assinTimer = setInterval(atualizarAssinatura, 20000);
    } catch (e) {
      if (e.message !== "Não autenticado") { erro.textContent = "Não foi possível conectar ao servidor."; erro.hidden = false; }
      console.error(e);
    } finally {
      btn.disabled = false;
      btn.textContent = "Enviar para assinatura";
    }
  });
}

function renderizarPedidoAssinatura(pedido, avisoErro) {
  const corpo = document.getElementById("assin-corpo");
  const titulos = { "Aguardando": "Aguardando assinaturas", "Concluído": "Todos assinaram", "Recusado": "Alguém recusou assinar" };
  const classe = { "Aguardando": "rs", "Concluído": "ok", "Recusado": "no" }[pedido.status] || "rs";
  const feitos = pedido.signatarios.filter((s) => s.assinado_em).length;
  const alguemAssinou = feitos > 0;
  corpo.innerHTML = `
    ${pedido.teste ? `<p class="assin__teste"><b>Modo de teste.</b> Este envio não tem validade jurídica.</p>` : ""}
    <div class="assin__status"><span class="hcard__chip ${classe}">${titulos[pedido.status] || pedido.status}</span>
      <small>${feitos} de ${pedido.signatarios.length} assinaram</small></div>
    ${avisoErro ? `<p class="assin__aviso">${esc(avisoErro)}</p>` : ""}
    <ul class="assin__lista">
      ${pedido.signatarios.map((s) => {
        const situacao = s.assinado_em ? `<span class="assin__ok">✓ Assinou em ${dataCurta(s.assinado_em)}</span>`
          : s.recusado_em ? `<span class="assin__no">Recusou em ${dataCurta(s.recusado_em)}</span>`
          : s.visualizado_em ? `Abriu o link, ainda não assinou` : "Ainda não abriu o link";
        const link = (!s.assinado_em && s.link)
          ? `<div class="assin__links"><a class="hcard__ac hcard__ac--forte" href="${esc(s.link)}" target="_blank" rel="noopener">Assinar agora</a>
             <button type="button" class="hcard__ac" data-copiar-link="${esc(s.link)}">Copiar link</button></div>` : "";
        const podeCorrigir = pedido.status === "Aguardando" && !alguemAssinou && !s.assinado_em && !s.recusado_em && s.email;
        const corrigir = podeCorrigir
          ? `<div class="assin__corrigir"><button type="button" class="hcard__ac" data-corrigir="${s.id}">Corrigir e-mail</button></div>` : "";
        return `<li class="assin__item" data-sig="${s.id}"><div><b>${esc(s.nome)}</b> <small>${esc(s.papel)}${s.email ? " · " + esc(s.email) : ""}</small></div>
          <div class="assin__sit">${situacao}</div>${link}${corrigir}</li>`;
      }).join("")}
    </ul>
    <p class="login-error" id="assin-erro" role="alert" hidden></p>
    <div class="assin__acoes">
      ${pedido.status === "Concluído"
        ? `<button type="button" class="btn btn--primary" id="assin-baixar" ${pedido.arquivo_assinado_disponivel ? "" : "disabled"}>${pedido.arquivo_assinado_disponivel ? "Baixar laudo assinado" : "Preparando o laudo assinado…"}</button>`
        : ""}
      ${pedido.status !== "Concluído" ? `<button type="button" class="btn" id="assin-atualizar">Atualizar</button>` : `<button type="button" class="btn" id="assin-atualizar">Conferir de novo</button>`}
      ${pedido.status !== "Concluído" ? `<button type="button" class="btn assin__cancelar" id="assin-cancelar-pedido">Cancelar pedido</button>` : ""}
    </div>`;
  document.getElementById("assin-atualizar").addEventListener("click", () => atualizarAssinatura(true));
  const baixar = document.getElementById("assin-baixar");
  if (baixar) baixar.addEventListener("click", () => baixarPdfVistoria(assinVistoriaId, `laudo_vistoria_${assinVistoriaId}_assinado.pdf`));
  const canc = document.getElementById("assin-cancelar-pedido");
  if (canc) {
    canc.addEventListener("click", () => {
      if (canc.dataset.confirmar !== "1") {
        canc.dataset.confirmar = "1";
        canc.textContent = "Confirmar cancelamento";
        canc.classList.add("is-perigo");
        return;
      }
      cancelarPedidoAssinatura();
    });
  }
  corpo.querySelectorAll("[data-corrigir]").forEach((b) => {
    b.addEventListener("click", () => abrirCorrecaoEmail(pedido, Number(b.dataset.corrigir), b));
  });
  corpo.querySelectorAll("[data-copiar-link]").forEach((b) => {
    b.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(b.dataset.copiarLink); b.textContent = "Link copiado"; }
      catch (_) { appPrompt("Selecione e copie o link.", { titulo: "Copiar link", valor: b.dataset.copiarLink, somenteLeitura: true, ok: "Fechar" }); }
    });
  });
}

let assinTentativasPreparo = 0;
async function atualizarAssinatura(manual) {
  if (!assinVistoriaId) return;
  const idAtual = assinVistoriaId;
  try {
    const resp = await fetchAutenticado(`${API_BASE}/api/vistorias/${idAtual}/assinatura?atualizar=true`);
    const dados = await resp.json().catch(() => ({}));
    if (idAtual !== assinVistoriaId) return;
    if (!resp.ok) {
      if (manual) {
        const erro = document.getElementById("assin-erro");
        if (erro) { erro.textContent = dados.detail || "Não foi possível atualizar agora."; erro.hidden = false; }
      }
      return;
    }
    if (dados.pedido) {
      renderizarPedidoAssinatura(dados.pedido);
      // Mesmo concluído, segue consultando até o PDF assinado chegar (a plataforma leva alguns minutos para gerá-lo).
      const preparando = dados.pedido.status === "Concluído" && !dados.pedido.arquivo_assinado_disponivel && assinTentativasPreparo < 15;
      if (preparando) assinTentativasPreparo += 1;
      if (dados.pedido.status !== "Aguardando" && !preparando) { clearInterval(assinTimer); assinTimer = null; }
    }
  } catch (e) { console.error(e); }
}

function abrirCorrecaoEmail(pedido, sigId, botao) {
  const s = pedido.signatarios.find((x) => x.id === sigId);
  const caixa = botao.closest(".assin__corrigir");
  caixa.innerHTML = `
    <label class="assin__corr-rot" for="corr-email">Novo e-mail de ${esc(s.nome)}</label>
    <input type="email" id="corr-email" class="assin__corr-in" inputmode="email" autocomplete="off" autocapitalize="off" spellcheck="false" value="${esc(s.email)}">
    <p class="assin__corr-aviso">Vamos enviar um novo pedido de assinatura para este e-mail. O link e o e-mail anteriores deixam de funcionar. Se alguém já tiver assinado, não é possível corrigir.</p>
    <p class="login-error" id="corr-erro" role="alert" hidden></p>
    <div class="assin__corr-acoes">
      <button type="button" class="btn btn--primary" id="corr-salvar">Salvar e reenviar</button>
      <button type="button" class="btn" id="corr-cancelar">Voltar</button>
    </div>`;
  const campo = document.getElementById("corr-email");
  campo.focus(); campo.select();
  document.getElementById("corr-cancelar").addEventListener("click", () => renderizarPedidoAssinatura(pedido));
  const salvar = document.getElementById("corr-salvar");
  salvar.addEventListener("click", async () => {
    const erro = document.getElementById("corr-erro");
    const email = campo.value.trim();
    erro.hidden = true;
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) { erro.textContent = "Digite um e-mail válido."; erro.hidden = false; return; }
    if (email.toLowerCase() === (s.email || "").toLowerCase()) { erro.textContent = "Esse é o mesmo e-mail que já foi enviado."; erro.hidden = false; return; }
    salvar.disabled = true; salvar.textContent = "Reenviando…";
    try {
      const resp = await fetchAutenticado(`${API_BASE}/api/vistorias/${assinVistoriaId}/assinatura/signatarios/${sigId}`, {
        method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email }),
      });
      const dados = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        const msg = typeof dados.detail === "string" ? dados.detail : "Não foi possível corrigir agora.";
        erro.textContent = msg; erro.hidden = false;
        salvar.disabled = false; salvar.textContent = "Salvar e reenviar";
        return;
      }
      renderizarPedidoAssinatura(dados);
      if (typeof mostrarToast === "function") mostrarToast("E-mail corrigido e novo pedido enviado");
    } catch (e) {
      if (e.message !== "Não autenticado") { erro.textContent = "Não foi possível conectar ao servidor."; erro.hidden = false; }
      salvar.disabled = false; salvar.textContent = "Salvar e reenviar";
      console.error(e);
    }
  });
}

async function cancelarPedidoAssinatura() {
  const erro = document.getElementById("assin-erro");
  try {
    const resp = await fetchAutenticado(`${API_BASE}/api/vistorias/${assinVistoriaId}/assinatura/cancelar`, { method: "POST" });
    const dados = await resp.json().catch(() => ({}));
    if (!resp.ok) { erro.textContent = dados.detail || "Não foi possível cancelar agora."; erro.hidden = false; return; }
    abrirAssinatura(assinVistoriaId);
  } catch (e) {
    if (e.message !== "Não autenticado") { erro.textContent = "Não foi possível conectar ao servidor."; erro.hidden = false; }
    console.error(e);
  }
}

async function baixarPdfVistoria(id, nomeArquivo) {
  try {
    const respPdf = await fetchAutenticado(`${API_BASE}/api/vistorias/${id}/pdf`);
    if (!respPdf.ok) {
      const d = await respPdf.json().catch(() => ({}));
      appAlert(typeof d.detail === "string" ? d.detail : "Não foi possível baixar o PDF.");
      return;
    }
    const blob = await respPdf.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = nomeArquivo || `laudo_vistoria_${id}.pdf`;
    a.click();
  } catch (e) {
    if (e.message !== "Não autenticado") appAlert("Não foi possível baixar o PDF.");
    console.error(e);
  }
}
