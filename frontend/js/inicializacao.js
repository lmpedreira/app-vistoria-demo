// ---------------------- Aviso de falta de sinal + service worker ----------------------
function atualizarAvisoOffline() {
  let el = document.getElementById("aviso-offline");
  const offline = navigator.onLine === false;
  if (!el && !offline) return;
  if (!el) {
    el = document.createElement("div");
    el.id = "aviso-offline";
    el.className = "aviso-offline";
    el.setAttribute("role", "status");
    el.textContent = "Sem sinal. Seus dados ficam guardados neste celular e as fotos são enviadas quando o sinal voltar.";
    document.body.appendChild(el);
  }
  el.hidden = !offline;
}
window.addEventListener("online", atualizarAvisoOffline);
window.addEventListener("offline", atualizarAvisoOffline);
atualizarAvisoOffline();
if ("serviceWorker" in navigator && location.protocol !== "file:") {
  window.addEventListener("load", () => { navigator.serviceWorker.register("sw.js").catch(() => {}); });
}

// ---------------------- Inicialização ----------------------
entrarModoNovoAmbiente();
iniciarSelectsDeEstado(document);
verificarLoginInicial();


// ---------------------- Exclusão de vistoria concluída (pede a senha) ----------------------
let exclusaoPendenteId = null;

function fecharModalExclusao() {
  document.getElementById("modal-exclusao").hidden = true;
  document.getElementById("exclusao-senha").value = "";
  document.getElementById("exclusao-erro").hidden = true;
  exclusaoPendenteId = null;
}

function pedirSenhaParaExcluir(id, aviso) {
  exclusaoPendenteId = id;
  document.getElementById("modal-exclusao-texto").textContent = aviso;
  document.getElementById("exclusao-erro").hidden = true;
  document.getElementById("exclusao-senha").value = "";
  document.getElementById("modal-exclusao").hidden = false;
  document.getElementById("exclusao-senha").focus();
}

document.getElementById("exclusao-cancelar").addEventListener("click", fecharModalExclusao);
document.getElementById("modal-exclusao").addEventListener("click", (ev) => {
  if (ev.target.id === "modal-exclusao") fecharModalExclusao();
});
document.addEventListener("keydown", (ev) => {
  if (ev.key === "Escape" && !document.getElementById("modal-exclusao").hidden) fecharModalExclusao();
});

document.getElementById("form-exclusao").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const id = exclusaoPendenteId;
  const senha = document.getElementById("exclusao-senha").value;
  const erro = document.getElementById("exclusao-erro");
  const btn = document.getElementById("exclusao-confirmar");
  if (!id) return;
  if (!senha) {
    erro.textContent = "Digite sua senha para confirmar.";
    erro.hidden = false;
    return;
  }
  const pararProgresso = iniciarProgresso(btn, "Excluindo…");
  try {
    const resp = await fetchAutenticado(`${API_BASE}/api/vistorias/${id}`, {
      method: "DELETE",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ senha }),
    });
    if (!resp.ok) {
      const dados = await resp.json().catch(() => ({}));
      erro.textContent = dados.detail || "Não foi possível excluir a vistoria.";
      erro.hidden = false;
      document.getElementById("exclusao-senha").select();
      return;
    }
    fecharModalExclusao();
    carregarHistorico(paginaHistoricoAtual);
  } catch (e) {
    if (e.message !== "Não autenticado") {
      erro.textContent = "Não foi possível conectar ao servidor.";
      erro.hidden = false;
    }
    console.error(e);
  } finally {
    pararProgresso();
  }
});
