// ---------------------- Histórico (paginado) ----------------------

const CORES_STATUS = { "Em andamento": "#B25E00", "Concluída": "#2E7D32" };
let paginaHistoricoAtual = 1;
const filtroHistorico = { status: "", meus: false, busca: "" };

async function carregarHistorico(pagina = 1) {
  const lista = document.getElementById("lista-historico");
  lista.innerHTML = `<p class="hist__vazio">Carregando…</p>`;
  paginaHistoricoAtual = pagina;
  sincronizarFiltrosHistorico();

  try {
    const filtros = `&status=${encodeURIComponent(filtroHistorico.status)}&meus=${filtroHistorico.meus}&busca=${encodeURIComponent(filtroHistorico.busca)}`;
    const resp = await fetchAutenticado(`${API_BASE}/api/vistorias?pagina=${pagina}&por_pagina=20${filtros}`);
    const dados = await resp.json();

    if (dados.itens.length === 0) {
      const filtrando = filtroHistorico.busca || filtroHistorico.status || filtroHistorico.meus;
      lista.innerHTML = `<p class="hist__vazio">${filtrando ? "Nenhuma vistoria encontrada. Tente outra busca ou limpe os filtros." : "Nenhuma vistoria registrada ainda."}</p>`;
    } else {
      lista.innerHTML = "";
      dados.itens.forEach((v) => {
        const concluida = v.status === "Concluída";
        const ehDono = corretorAtual && v.corretor.id === corretorAtual.id;
        const data = dataDoServidor(v.data_vistoria).toLocaleDateString("pt-BR");
        const acoes = [];
        const assinado = v.assinatura_status === "Concluído";
        const totalConcluida = v.situacao === "Concluída";
        if (v.pdf_disponivel) acoes.push(`<button type="button" class="hcard__ac" data-baixar-pdf="${v.id}">${assinado ? "Baixar assinado" : "Baixar PDF"}</button>`);
        if (concluida && (ehDono || corretorEhAdministrador)) acoes.push(`<button type="button" class="hcard__ac ${assinado ? "" : "hcard__ac--forte"}" data-assinatura-vistoria="${v.id}">${assinado || v.assinatura_status ? "Assinaturas" : "Enviar p/ assinatura"}</button>`);
        if (!concluida && (ehDono || corretorEhAdministrador)) acoes.push(`<button type="button" class="hcard__ac hcard__ac--forte" data-continuar-vistoria="${v.id}">Continuar</button>`);
        if (concluida && !totalConcluida && (ehDono || corretorEhAdministrador)) acoes.push(`<button type="button" class="hcard__ac" data-editar-vistoria="${v.id}">Editar</button>`);
        if (corretorEhAdministrador) acoes.push(`<button type="button" class="hcard__ac hcard__ac--perigo" data-excluir-vistoria="${v.id}" data-concluida="${concluida ? "1" : "0"}">Excluir</button>`);
        const card = document.createElement("article");
        card.className = "hcard";
        card.innerHTML = `
          <div class="hcard__topo">
            <span class="hcard__chips"><span class="hcard__chip ${totalConcluida ? "ok" : concluida ? "sg sg--esp" : "rs"}">${totalConcluida ? "Concluída" : concluida ? "Aguardando assinatura" : "Em andamento"}</span>${
              v.assinatura_status === "Concluído" ? `<span class="hcard__chip sg">Assinada</span>`
              : totalConcluida ? `<span class="hcard__chip sg">Assinada fora do app</span>`
              : v.assinatura_status === "Recusado" ? `<span class="hcard__chip no">Assinatura recusada</span>` : ""}</span>
            <span class="hcard__proto">${protocoloDaVistoria(v.id)}</span>
          </div>
          <h3 class="hcard__end">${esc(v.endereco || "Endereço não informado")}</h3>
          <p class="hcard__meta">${esc(v.tipo_vistoria)} · ${data} · ${esc(v.corretor.nome)}</p>
          ${acoes.length ? `<div class="hcard__acoes">${acoes.join("")}</div>` : ""}`;
        lista.appendChild(card);
      });

      lista.querySelectorAll("[data-baixar-pdf]").forEach((botao) => {
        botao.addEventListener("click", async () => {
          const id = botao.dataset.baixarPdf;
          try {
            const respPdf = await fetchAutenticado(`${API_BASE}/api/vistorias/${id}/pdf`);
            const blob = await respPdf.blob();
            const url = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = `laudo_vistoria_${id}.pdf`;
            a.click();
          } catch (e) {
            appAlert("Não foi possível baixar o PDF.");
            console.error(e);
          }
        });
      });

      lista.querySelectorAll("[data-assinatura-vistoria]").forEach((botao) => {
        botao.addEventListener("click", () => abrirAssinatura(Number(botao.dataset.assinaturaVistoria)));
      });

      lista.querySelectorAll("[data-continuar-vistoria]").forEach((botao) => {
        botao.addEventListener("click", () => retomarVistoria(botao.dataset.continuarVistoria));
      });

      lista.querySelectorAll("[data-editar-vistoria]").forEach((botao) => {
        botao.addEventListener("click", () => pedirSenhaParaEditar(botao.dataset.editarVistoria));
      });

      lista.querySelectorAll("[data-excluir-vistoria]").forEach((botao) => {
        botao.addEventListener("click", async () => {
          const id = botao.dataset.excluirVistoria;
          const concluida = botao.dataset.concluida === "1";
          const aviso = `Excluir a vistoria #${id}? Essa ação apaga o laudo, as fotos e os documentos ligados a ela, e não pode ser desfeita.`;
          if (concluida) {
            pedirSenhaParaExcluir(id, aviso);
            return;
          }
          if (!(await appConfirm(aviso, { titulo: "Excluir vistoria", ok: "Excluir", perigo: true }))) return;
          try {
            const resp = await fetchAutenticado(`${API_BASE}/api/vistorias/${id}`, { method: "DELETE" });
            if (!resp.ok) throw new Error("Falha ao excluir vistoria");
            carregarHistorico(paginaHistoricoAtual);
          } catch (e) {
            if (e.message !== "Não autenticado") appAlert("Não foi possível excluir a vistoria.");
            console.error(e);
          }
        });
      });
    }

    document.getElementById("paginacao-info").textContent =
      `${dados.total} vistoria${dados.total === 1 ? "" : "s"}` + (dados.total_paginas > 1 ? ` · página ${dados.pagina} de ${dados.total_paginas}` : "");
    document.getElementById("paginacao-historico").hidden = dados.total_paginas <= 1;
    document.getElementById("btn-pagina-anterior").disabled = dados.pagina <= 1;
    document.getElementById("btn-pagina-proxima").disabled = dados.pagina >= dados.total_paginas;
  } catch (e) {
    if (e.message !== "Não autenticado") lista.innerHTML = `<p class="hist__vazio">Não foi possível carregar as vistorias. Verifique a conexão e tente de novo.</p>`;
    console.error(e);
  }
}

function sincronizarFiltrosHistorico() {
  document.querySelectorAll("[data-filtro-status]").forEach((b) => {
    b.classList.toggle("is-on", b.dataset.filtroStatus === filtroHistorico.status);
  });
  const meus = document.getElementById("hist-meus");
  meus.classList.toggle("is-on", filtroHistorico.meus);
  meus.setAttribute("aria-pressed", filtroHistorico.meus ? "true" : "false");
  const campo = document.getElementById("hist-busca");
  if (campo.value !== filtroHistorico.busca) campo.value = filtroHistorico.busca;
}

document.querySelectorAll("[data-filtro-status]").forEach((b) => {
  b.addEventListener("click", () => {
    filtroHistorico.status = b.dataset.filtroStatus;
    carregarHistorico(1);
  });
});
document.getElementById("hist-meus").addEventListener("click", () => {
  filtroHistorico.meus = !filtroHistorico.meus;
  carregarHistorico(1);
});
let temporizadorBusca = null;
document.getElementById("hist-busca").addEventListener("input", (ev) => {
  clearTimeout(temporizadorBusca);
  temporizadorBusca = setTimeout(() => {
    filtroHistorico.busca = ev.target.value.trim();
    carregarHistorico(1);
  }, 350);
});

document.getElementById("btn-pagina-anterior").addEventListener("click", () => {
  if (paginaHistoricoAtual > 1) carregarHistorico(paginaHistoricoAtual - 1);
});
document.getElementById("btn-pagina-proxima").addEventListener("click", () => {
  carregarHistorico(paginaHistoricoAtual + 1);
});

// ---------------------- Menu: atalho dos rascunhos ----------------------
(function ligarAtalhoRascunho() {
  const el = document.getElementById("stat-rascunho");
  const abrir = () => abrirVistoriasSalvas({ status: "Em andamento", meus: true });
  el.addEventListener("click", abrir);
  el.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); abrir(); } });
})();

// ---------------------- Administração de corretores (somente administrador) ----------------------
async function carregarListaCorretores() {
  const caixa = document.getElementById("lista-corretores");
  caixa.textContent = "Carregando…";
  try {
    const resp = await fetchAutenticado(`${API_BASE}/api/corretores`);
    if (!resp.ok) throw new Error("falha");
    const lista = await resp.json();
    caixa.innerHTML = "";
    lista.forEach((c) => {
      const linha = document.createElement("div");
      linha.className = "corretor-linha";
      const eu = corretorAtual && c.id === corretorAtual.id;
      linha.innerHTML = `
        <div class="corretor-linha__dados">
          <strong>${esc(c.nome)}</strong>
          <small>${esc(c.email)} · CRECI ${esc(c.creci)}</small>
          <span>${c.administrador ? '<em class="tag-adm">Administrador</em>' : ""}${c.ativo ? "" : '<em class="tag-inativo">Acesso desativado</em>'}</span>
        </div>
        <div class="corretor-linha__acoes">
          <button type="button" class="btn-link-acao" data-senha="${c.id}">Nova senha</button>
          ${eu ? "" : `<button type="button" class="btn-link-acao ${c.ativo ? "btn-link-acao--excluir" : ""}" data-ativo="${c.id}" data-valor="${c.ativo ? "0" : "1"}">${c.ativo ? "Desativar" : "Reativar"}</button>`}
        </div>`;
      caixa.appendChild(linha);
    });
    caixa.querySelectorAll("[data-senha]").forEach((b) =>
      b.addEventListener("click", async () => {
        const nova = await appPrompt("Digite a nova senha (mínimo 8 caracteres).", { titulo: "Redefinir senha", tipo: "password", minimo: 8, ok: "Redefinir" });
        if (!nova) return;
        const r = await fetchAutenticado(`${API_BASE}/api/corretores/${b.dataset.senha}/senha`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ senha: nova }),
        });
        const d = await r.json().catch(() => ({}));
        appAlert(r.ok ? "Senha redefinida." : d.detail || "Não foi possível redefinir a senha.");
      })
    );
    caixa.querySelectorAll("[data-ativo]").forEach((b) =>
      b.addEventListener("click", async () => {
        const ativar = b.dataset.valor === "1";
        if (!ativar && !(await appConfirm("Ele não conseguirá mais entrar no app.", { titulo: "Desativar este corretor?", ok: "Desativar", perigo: true }))) return;
        const r = await fetchAutenticado(`${API_BASE}/api/corretores/${b.dataset.ativo}/ativo?ativo=${ativar}`, { method: "POST" });
        const d = await r.json().catch(() => ({}));
        if (!r.ok) appAlert(d.detail || "Não foi possível alterar o acesso.");
        carregarListaCorretores();
      })
    );
  } catch (e) {
    if (e.message !== "Não autenticado") caixa.textContent = "Não foi possível carregar a lista.";
  }
}

function abrirCorretores() {
  document.getElementById("corretores-erro").hidden = true;
  document.getElementById("modal-corretores").hidden = false;
  carregarListaCorretores();
}
function fecharCorretores() {
  document.getElementById("modal-corretores").hidden = true;
  document.getElementById("form-corretor").reset();
}
document.getElementById("corretores-fechar").addEventListener("click", fecharCorretores);
document.getElementById("modal-corretores").addEventListener("click", (ev) => {
  if (ev.target.id === "modal-corretores") fecharCorretores();
});
document.getElementById("form-corretor").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const erro = document.getElementById("corretores-erro");
  erro.hidden = true;
  try {
    const resp = await fetchAutenticado(`${API_BASE}/api/corretores`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        nome: document.getElementById("novo-corretor-nome").value,
        creci: document.getElementById("novo-corretor-creci").value,
        email: document.getElementById("novo-corretor-email").value,
        senha: document.getElementById("novo-corretor-senha").value,
        administrador: document.getElementById("novo-corretor-admin").checked,
      }),
    });
    const dados = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      erro.textContent = dados.detail || "Não foi possível cadastrar o corretor.";
      erro.hidden = false;
      return;
    }
    document.getElementById("form-corretor").reset();
    carregarListaCorretores();
  } catch (e) {
    if (e.message !== "Não autenticado") {
      erro.textContent = "Não foi possível conectar ao servidor.";
      erro.hidden = false;
    }
  }
});
