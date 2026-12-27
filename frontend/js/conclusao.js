// ---------------------- Carimbo 3D ao concluir ----------------------
// Coreografia: a folha aparece inclinada (perspectiva) -> o carimbo desce -> impacto (squash, onda,
// respingos, vibração) -> o carimbo sobe e revela o selo -> a folha se levanta -> aparece o resultado.
// Tudo com Web Animations API (transform/opacity, sem reflow). Com "reduzir movimento", só mostra o selo.
let temporizadorConclusao = null;
let execucaoCarimbo = 0;
const MESES_SELO = ["JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"];
const ESPERA = (ms) => new Promise((r) => { temporizadorConclusao = setTimeout(r, ms); });

function dataDoSelo(d = new Date()) {
  return `${String(d.getDate()).padStart(2, "0")} ${MESES_SELO[d.getMonth()]} ${d.getFullYear()}`;
}

// Selo redondo: logo ao centro (em tinta de um só tom) e texto curvo. Os filtros ficam em index.html.
function criarSeloSvg(sufixo, data) {
  return `<svg viewBox="0 0 240 240" aria-hidden="true" focusable="false">
    <defs>
      <path id="selo-t-${sufixo}" d="M 28,120 a 92,92 0 1,1 184,0"/>
      <path id="selo-b-${sufixo}" d="M 14,120 a 106,106 0 0,0 212,0"/>
    </defs>
    <g filter="url(#vn-rugoso)" fill="#1C2030">
      <circle cx="120" cy="120" r="116" fill="none" stroke="#1C2030" stroke-width="4"/>
      <text font-family="Archivo, system-ui, sans-serif" font-size="15" font-weight="800" letter-spacing="3.2" text-anchor="middle"><textPath href="#selo-t-${sufixo}" startOffset="50%">VISTORIA CONCLUÍDA</textPath></text>
      <text font-family="Archivo, system-ui, sans-serif" font-size="14" font-weight="800" letter-spacing="3" text-anchor="middle"><textPath href="#selo-b-${sufixo}" startOffset="50%">${esc(data)}</textPath></text>
      <text x="21" y="125" font-size="13" text-anchor="middle">★</text>
      <text x="219" y="125" font-size="13" text-anchor="middle">★</text>
      <image href="assets/logo-marca.png" x="34" y="34" width="172" height="172" filter="url(#vn-tinta-logo)"/>
    </g>
  </svg>`;
}

function cancelarCarimbo() {
  execucaoCarimbo++;
  clearTimeout(temporizadorConclusao);
  document.querySelectorAll("#carimbo-palco, #carimbo-palco *").forEach((el) => {
    if (el.getAnimations) el.getAnimations().forEach((a) => a.cancel());
  });
}

async function executarCarimbo(token, reduzir) {
  const el = (id) => document.getElementById(id);
  const folha = el("carimbo-folha"), carimbo = el("carimbo"), marca = el("carimbo-marca"), sombra = el("carimbo-sombra");
  const onda = el("carimbo-onda"), luz = el("carimbo-luz"), leg = el("carimbo-leg"), palco = el("carimbo-palco"), resp = el("carimbo-respingos");
  const vivo = () => token === execucaoCarimbo;
  const anim = (alvo, frames, opts) => {
    const a = alvo.animate(frames, { fill: "forwards", ...opts });
    return a.finished.catch(() => {});
  };
  const PLANA = "rotateX(0deg) scale(1.04)";
  const INCLINADA = "rotateX(62deg)";

  leg.textContent = "Registrando a vistoria…";
  resp.innerHTML = "";

  if (reduzir || !marca.animate) {
    folha.style.transform = PLANA;
    marca.style.opacity = "1";
    leg.textContent = "Vistoria registrada";
    await ESPERA(700);
    return;
  }

  // estado inicial
  folha.style.transform = INCLINADA;
  [marca, sombra, onda, luz, carimbo].forEach((x) => { x.style.opacity = "0"; });

  // 1) a folha entra
  await anim(folha, [
    { opacity: 0, transform: "rotateX(62deg) translateZ(-70px) scale(.9)" },
    { opacity: 1, transform: `${INCLINADA} translateZ(0) scale(1)` },
  ], { duration: 280, easing: "cubic-bezier(.2,.8,.2,1)" });
  if (!vivo()) return;

  // 2) o carimbo desce (sombra cresce e fica mais nítida ao se aproximar)
  const descida = 520;
  anim(sombra, [
    { opacity: .1, transform: "translate(-50%,-50%) scale(.5)", filter: "blur(12px)" },
    { opacity: .6, transform: "translate(-50%,-50%) scale(1)", filter: "blur(2px)" },
  ], { duration: descida, easing: "cubic-bezier(.5,0,.95,.55)" });
  await anim(carimbo, [
    { opacity: 0, transform: "translateY(-175px) rotate(-6deg) scale(1.1)" },
    { opacity: 1, offset: .2 },
    { opacity: 1, transform: "translateY(0) rotate(0deg) scale(1)" },
  ], { duration: descida, easing: "cubic-bezier(.5,0,.95,.55)" });
  if (!vivo()) return;

  // 3) impacto
  if (navigator.vibrate) { try { navigator.vibrate(22); } catch (_) {} }
  leg.textContent = "Carimbando…";
  anim(carimbo, [
    { transform: "translateY(0) scale(1,1)" },
    { transform: "translateY(7px) scale(1.04,.92)", offset: .45 },
    { transform: "translateY(0) scale(1,1)" },
  ], { duration: 190, easing: "ease-out" });
  anim(marca, [
    { opacity: 0, transform: "rotate(-8deg) scale(1.22)" },
    { opacity: .94, transform: "rotate(-8deg) scale(1)" },
  ], { duration: 210, easing: "cubic-bezier(.2,.9,.3,1)" });
  anim(onda, [
    { opacity: .8, transform: "scale(.55)" },
    { opacity: 0, transform: "scale(2.1)" },
  ], { duration: 560, easing: "cubic-bezier(.1,.7,.3,1)" });
  anim(luz, [{ opacity: 0 }, { opacity: .9, offset: .2 }, { opacity: 0 }], { duration: 650, easing: "ease-out" });
  anim(palco, [
    { transform: "translate(0,0)" }, { transform: "translate(0,3px)", offset: .25 },
    { transform: "translate(0,-1px)", offset: .6 }, { transform: "translate(0,0)" },
  ], { duration: 220, easing: "ease-out" });
  // respingos de tinta (no plano da folha)
  for (let n = 0; n < 12; n++) {
    const p = document.createElement("b");
    const tam = 2 + Math.random() * 3.5;
    const ang = Math.random() * Math.PI * 2;
    const dist = 105 + Math.random() * 45;
    p.style.width = p.style.height = tam + "px";
    resp.appendChild(p);
    anim(p, [
      { opacity: .9, transform: "translate(0,0) scale(1)" },
      { opacity: 0, transform: `translate(${Math.cos(ang) * dist}px,${Math.sin(ang) * dist}px) scale(.4)` },
    ], { duration: 380 + Math.random() * 200, easing: "cubic-bezier(.1,.8,.3,1)" });
  }
  await ESPERA(280);
  if (!vivo()) return;

  // 4) o carimbo sobe, revelando o selo; a folha se levanta
  anim(sombra, [{ opacity: .6, transform: "translate(-50%,-50%) scale(1)" }, { opacity: 0, transform: "translate(-50%,-50%) scale(.6)" }],
    { duration: 380, easing: "ease-out" });
  anim(carimbo, [
    { opacity: 1, transform: "translateY(0) rotate(0deg) scale(1)" },
    { opacity: 0, transform: "translateY(-150px) rotate(5deg) scale(1.08)" },
  ], { duration: 440, easing: "cubic-bezier(.2,.7,.2,1)" });
  await ESPERA(150);
  if (!vivo()) return;
  leg.textContent = "Vistoria registrada";
  await anim(folha, [
    { transform: `${INCLINADA} scale(1)` },
    { transform: PLANA },
  ], { duration: 720, easing: "cubic-bezier(.22,.9,.24,1)" });
  if (!vivo()) return;
  await ESPERA(520);
}

function revelarConclusao() {
  const giro = document.getElementById("conclusao-giro");
  const conteudo = document.getElementById("conclusao-conteudo");
  giro.hidden = true;
  conteudo.hidden = false;
  conteudo.style.animation = "none";
  void conteudo.offsetWidth;
  conteudo.style.animation = "";
  const selo = document.getElementById("selo-final");
  selo.classList.remove("is-entrando");
  void selo.offsetWidth;
  selo.classList.add("is-entrando");
}

function animarConclusao() {
  const giro = document.getElementById("conclusao-giro");
  const conteudo = document.getElementById("conclusao-conteudo");
  cancelarCarimbo();
  const token = execucaoCarimbo;
  const reduzir = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const data = dataDoSelo();
  document.getElementById("carimbo-proto").textContent = protocoloDaVistoria(estado.vistoriaId);
  document.getElementById("carimbo-marca").innerHTML = criarSeloSvg("g", data);
  document.getElementById("selo-final").innerHTML = criarSeloSvg("p", data);

  conteudo.hidden = true;
  giro.hidden = false;
  giro.onclick = () => { if (token === execucaoCarimbo) { cancelarCarimbo(); revelarConclusao(); } }; // toque pula a animação
  executarCarimbo(token, reduzir).then(() => {
    if (token !== execucaoCarimbo) return;
    revelarConclusao();
  });
}

document.getElementById("btn-nova-vistoria").addEventListener("click", mostrarHub);

// ---------------------- Observações gerais (texto + fotos) ----------------------
const MAX_FOTOS_OBS = 20;

async function salvarObservacoes() {
  if (!estado.vistoriaId) return;
  const texto = document.getElementById("imovel-observacoes").value.trim();
  const resp = await fetchAutenticado(`${API_BASE}/api/vistorias/${estado.vistoriaId}/observacoes`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ observacoes_gerais: texto }),
  });
  if (!resp.ok) throw new Error("Falha ao salvar as observações gerais");
}

document.getElementById("imovel-observacoes").addEventListener("blur", () => {
  salvarObservacoes().catch((e) => console.error(e)); // também salva ao finalizar
});

async function renderizarFotosObs() {
  const container = document.getElementById("obs-fotos-preview");
  container.innerHTML = "";
  document.getElementById("obs-photo-count").textContent = String(estado.fotosObs.length);
  const contador = document.getElementById("obs-fotos-contador");
  contador.textContent = `${estado.fotosObs.length}/${MAX_FOTOS_OBS} fotos`;
  contador.classList.toggle("cheio", estado.fotosObs.length >= MAX_FOTOS_OBS);

  for (const foto of estado.fotosObs) {
    const item = document.createElement("div");
    item.className = "foto-preview-item";
    item.innerHTML = `<img alt="Foto das observações gerais"><button type="button" title="Remover">×</button>`;
    if (!foto.urlLocal && foto.id) {
      try {
        const resp = await fetchAutenticado(`${API_BASE}/api/fotos-observacoes/${foto.id}/arquivo`);
        foto.urlLocal = URL.createObjectURL(await resp.blob());
      } catch (e) { console.error(e); }
    }
    if (foto.urlLocal) item.querySelector("img").src = foto.urlLocal;
    item.querySelector("button").addEventListener("click", async () => {
      try {
        const resp = await fetchAutenticado(`${API_BASE}/api/fotos-observacoes/${foto.id}`, { method: "DELETE" });
        if (!resp.ok) throw new Error("falha");
      } catch (e) {
        if (e.message !== "Não autenticado") appAlert("Não foi possível remover a foto agora. Verifique a conexão e tente de novo.");
        return;
      }
      estado.fotosObs = estado.fotosObs.filter((f) => f !== foto);
      renderizarFotosObs();
    });
    container.appendChild(item);
  }
}

async function aoEscolherFotosObs(ev) {
  const arquivos = Array.from(ev.target.files || []);
  ev.target.value = "";
  if (arquivos.length === 0 || !estado.vistoriaId) return;
  const vagas = MAX_FOTOS_OBS - estado.fotosObs.length;
  if (arquivos.length > vagas) appAlert(`Só cabem mais ${Math.max(vagas, 0)} foto(s) nas observações gerais (limite de ${MAX_FOTOS_OBS}).`);
  for (const original of arquivos.slice(0, Math.max(vagas, 0))) {
    try {
      const arquivo = await reduzirImagem(original);
      const formData = new FormData();
      formData.append("arquivo", arquivo);
      const resp = await fetchAutenticado(`${API_BASE}/api/vistorias/${estado.vistoriaId}/fotos-observacoes`, { method: "POST", body: formData });
      if (!resp.ok) throw new Error("falha");
      const f = await resp.json();
      estado.fotosObs.push({ id: f.id, urlLocal: URL.createObjectURL(arquivo) });
      await renderizarFotosObs();
    } catch (e) {
      if (e.message !== "Não autenticado") appAlert("Não foi possível enviar a foto. Verifique a conexão e tente de novo.");
      console.error(e);
      break;
    }
  }
}
document.getElementById("obs-fotos-camera").addEventListener("change", aoEscolherFotosObs);
document.getElementById("obs-fotos-galeria").addEventListener("change", aoEscolherFotosObs);
document.getElementById("btn-obs-tirar-foto").addEventListener("click", () => document.getElementById("obs-fotos-camera").click());
document.getElementById("btn-obs-galeria").addEventListener("click", () => document.getElementById("obs-fotos-galeria").click());

// ---------------------- Editar vistoria concluída (pede a senha) ----------------------
let edicaoPendenteId = null;
let modoSenha = "editar"; // "editar" reabre o laudo; "concluir" conclui sem assinatura digital

function fecharModalEdicao() {
  document.getElementById("modal-edicao").hidden = true;
  document.getElementById("edicao-senha").value = "";
  document.getElementById("edicao-erro").hidden = true;
  edicaoPendenteId = null;
}

function configurarModalSenha(modo) {
  modoSenha = modo;
  const concluir = modo === "concluir";
  document.getElementById("modal-edicao-titulo").textContent = concluir ? "Concluir sem assinatura digital" : "Editar vistoria concluída";
  document.getElementById("modal-edicao-texto").textContent = concluir
    ? "Use quando o laudo foi assinado fora do app, no papel por exemplo. Depois de concluída, a vistoria não pode mais ser alterada. Confirme sua senha."
    : "Para alterar um laudo já finalizado, confirme sua senha. Ao terminar, finalize de novo para gerar o PDF atualizado.";
  document.getElementById("edicao-confirmar").textContent = concluir ? "Concluir vistoria" : "Editar vistoria";
}

function pedirSenhaParaConcluir(id) {
  configurarModalSenha("concluir");
  edicaoPendenteId = id;
  document.getElementById("edicao-erro").hidden = true;
  document.getElementById("edicao-senha").value = "";
  document.getElementById("modal-edicao").hidden = false;
  document.getElementById("edicao-senha").focus();
}

function pedirSenhaParaEditar(id) {
  configurarModalSenha("editar");
  edicaoPendenteId = id;
  document.getElementById("edicao-erro").hidden = true;
  document.getElementById("edicao-senha").value = "";
  document.getElementById("modal-edicao").hidden = false;
  document.getElementById("edicao-senha").focus();
}

document.getElementById("edicao-cancelar").addEventListener("click", fecharModalEdicao);
document.getElementById("modal-edicao").addEventListener("click", (ev) => {
  if (ev.target.id === "modal-edicao") fecharModalEdicao();
});
document.addEventListener("keydown", (ev) => {
  if (ev.key === "Escape" && !document.getElementById("modal-edicao").hidden) fecharModalEdicao();
});
document.getElementById("btn-editar-concluida").addEventListener("click", () => {
  if (estado.vistoriaId) pedirSenhaParaEditar(estado.vistoriaId);
});

document.getElementById("form-edicao").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const id = edicaoPendenteId;
  const senha = document.getElementById("edicao-senha").value;
  const erro = document.getElementById("edicao-erro");
  const btn = document.getElementById("edicao-confirmar");
  if (!id) return;
  if (!senha) {
    erro.textContent = "Digite sua senha para confirmar.";
    erro.hidden = false;
    return;
  }
  const pararProgresso = iniciarProgresso(btn, modoSenha === "concluir" ? "Concluindo…" : "Abrindo…");
  try {
    const concluindo = modoSenha === "concluir";
    const resp = await fetchAutenticado(`${API_BASE}/api/vistorias/${id}/${concluindo ? "concluir-sem-assinatura" : "reabrir"}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ senha }),
    });
    if (!resp.ok) {
      const dados = await resp.json().catch(() => ({}));
      erro.textContent = dados.detail || (concluindo ? "Não foi possível concluir a vistoria." : "Não foi possível reabrir a vistoria.");
      erro.hidden = false;
      document.getElementById("edicao-senha").select();
      return;
    }
    fecharModalEdicao();
    if (concluindo) {
      mostrarToast("Vistoria concluída");
      if (!document.getElementById("view-historico").hidden) carregarHistorico(paginaHistoricoAtual);
      else carregarInicio();
    } else {
      await retomarVistoria(id);
    }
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
