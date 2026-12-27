// ---------------------- Fotos: fila de envio (funciona com sinal ruim) ----------------------
// Cada foto é primeiro guardada no próprio celular (IndexedDB) e depois enviada.
// Se o sinal cair, ela continua guardada e é enviada sozinha quando voltar —
// inclusive se o corretor fechar e reabrir o app. O servidor ignora reenvios
// repetidos (id_cliente), então a foto nunca duplica.

function novoId() {
  const bruto = window.crypto && crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random().toString(16).slice(2);
  return bruto.replace(/-/g, "").slice(0, 32);
}

async function reduzirImagem(arquivo, lado = 2200, qualidade = 0.85) {
  // Fotos de celular têm vários MB; reduzir acelera muito o envio com sinal fraco.
  try {
    if (!arquivo.type.startsWith("image/") || arquivo.type === "image/gif") return arquivo;
    const bmp = await createImageBitmap(arquivo);
    const escala = Math.min(1, lado / Math.max(bmp.width, bmp.height));
    if (escala === 1 && arquivo.size < 1.5 * 1024 * 1024) {
      if (bmp.close) bmp.close();
      return arquivo;
    }
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bmp.width * escala);
    canvas.height = Math.round(bmp.height * escala);
    canvas.getContext("2d").drawImage(bmp, 0, 0, canvas.width, canvas.height);
    if (bmp.close) bmp.close();
    const blob = await new Promise((r) => canvas.toBlob(r, "image/jpeg", qualidade));
    if (!blob || blob.size >= arquivo.size) return arquivo;
    return new File([blob], (arquivo.name || "foto").replace(/\.[^.]+$/, "") + ".jpg", { type: "image/jpeg" });
  } catch (e) {
    return arquivo; // formato que o navegador não decodifica (ex.: HEIC): envia o original
  }
}

const FilaFotos = (() => {
  const NOME_DB = "vn_fila_fotos";
  const LOJA = "fotos";
  const memoria = new Map(); // reserva caso o navegador não ofereça IndexedDB
  const gruposCriados = new Map(); // grupo do ambiente -> id do ambiente no servidor
  const ouvintes = { foto: [], ambiente: [] };
  let dbPromessa = null;
  let enviando = false;
  let totalPendente = 0;

  function abrirDb() {
    if (dbPromessa) return dbPromessa;
    dbPromessa = new Promise((resolve) => {
      try {
        if (!window.indexedDB) return resolve(null);
        const req = indexedDB.open(NOME_DB, 1);
        req.onupgradeneeded = () => req.result.createObjectStore(LOJA, { keyPath: "idCliente" });
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => resolve(null);
        req.onblocked = () => resolve(null);
      } catch (e) {
        resolve(null);
      }
    });
    return dbPromessa;
  }

  async function pedir(modo, fn) {
    const db = await abrirDb();
    if (!db) return null;
    return new Promise((resolve) => {
      try {
        const t = db.transaction(LOJA, modo);
        const req = fn(t.objectStore(LOJA));
        t.oncomplete = () => resolve(req ? req.result : true);
        t.onerror = () => resolve(null);
        t.onabort = () => resolve(null);
      } catch (e) {
        resolve(null);
      }
    });
  }

  async function guardar(item) {
    memoria.set(item.idCliente, item);
    await pedir("readwrite", (s) => s.put(item));
  }
  async function apagar(idCliente) {
    memoria.delete(idCliente);
    await pedir("readwrite", (s) => s.delete(idCliente));
  }
  async function listar() {
    const doDb = await pedir("readonly", (s) => s.getAll());
    const mapa = new Map((Array.isArray(doDb) ? doDb : []).map((i) => [i.idCliente, i]));
    memoria.forEach((v, k) => {
      if (!mapa.has(k)) mapa.set(k, v);
    });
    return [...mapa.values()].sort((a, b) => a.criadoEm - b.criadoEm);
  }
  async function meusItens(vistoriaId) {
    if (!corretorAtual) return [];
    return (await listar()).filter((i) => i.corretorId === corretorAtual.id && (vistoriaId == null || i.vistoriaId === vistoriaId));
  }

  function emitir(tipo, dados) {
    ouvintes[tipo].forEach((fn) => {
      try { fn(dados); } catch (e) { console.error(e); }
    });
  }

  async function atualizarAviso() {
    const caixa = document.getElementById("aviso-conexao");
    if (!caixa) return;
    totalPendente = (await meusItens()).length;
    const offline = typeof navigator !== "undefined" && navigator.onLine === false;
    let texto = "";
    let classe = "";
    if (offline) {
      texto = totalPendente
        ? `Sem conexão. ${totalPendente} foto(s) guardada(s) no celular — serão enviadas quando o sinal voltar.`
        : "Sem conexão. O que você preencher continua na tela; tente salvar quando o sinal voltar.";
      classe = "is-offline";
    } else if (totalPendente) {
      texto = enviando ? `Enviando ${totalPendente} foto(s)…` : `${totalPendente} foto(s) aguardando envio. O app tenta de novo sozinho.`;
      classe = "is-fila";
    }
    caixa.hidden = !texto || !corretorAtual;
    caixa.textContent = texto;
    caixa.className = "aviso-conexao " + classe;
  }

  async function requisitar(url, opts) {
    const ctrl = new AbortController();
    const limite = setTimeout(() => ctrl.abort(), 90000);
    try {
      const resp = await fetchAutenticado(url, { ...opts, signal: ctrl.signal });
      if (resp.ok) return { estado: "ok", dados: await resp.json() };
      const corpo = await resp.json().catch(() => ({}));
      if (resp.status >= 500 || resp.status === 429 || resp.status === 408) return { estado: "rede" };
      return { estado: "recusada", mensagem: corpo.detail || "O servidor recusou a foto." };
    } catch (e) {
      return { estado: "rede" }; // sem sinal, tempo esgotado ou sessão expirada: mantém na fila
    } finally {
      clearTimeout(limite);
    }
  }

  async function enviarPendentes() {
    if (enviando || !corretorAtual || !obterToken()) return;
    enviando = true;
    const recusadas = [];
    try {
      atualizarAviso();
      for (const item of await meusItens()) {
        let ambienteId = item.ambienteId || gruposCriados.get(item.grupo) || null;
        if (!ambienteId) {
          const r = await requisitar(`${API_BASE}/api/vistorias/${item.vistoriaId}/ambientes`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ ...item.ambiente, id_cliente: item.grupo }),
          });
          if (r.estado === "rede") break;
          if (r.estado === "recusada") {
            recusadas.push(r.mensagem);
            await apagar(item.idCliente);
            continue;
          }
          ambienteId = r.dados.id;
          gruposCriados.set(item.grupo, ambienteId);
          emitir("ambiente", { grupo: item.grupo, ambiente: r.dados });
        }
        const form = new FormData();
        form.append("arquivo", item.arquivo, item.nomeArquivo || "foto.jpg");
        const r2 = await requisitar(`${API_BASE}/api/ambientes/${ambienteId}/fotos?id_cliente=${encodeURIComponent(item.idCliente)}`, {
          method: "POST",
          body: form,
        });
        if (r2.estado === "rede") break;
        if (r2.estado === "recusada") {
          recusadas.push(r2.mensagem);
          await apagar(item.idCliente);
          emitir("foto", { idCliente: item.idCliente, descartada: true });
          continue;
        }
        await apagar(item.idCliente);
        emitir("foto", { idCliente: item.idCliente, fotoId: r2.dados.id, ambienteId });
      }
    } finally {
      enviando = false;
      await atualizarAviso();
    }
    if (recusadas.length) appAlert(`${recusadas.length} foto(s) não puderam ser enviadas: ${[...new Set(recusadas)].join(" / ")}`);
  }

  async function adicionar({ arquivo, vistoriaId, grupo, ambienteId, ambiente }) {
    const item = {
      idCliente: novoId(),
      corretorId: corretorAtual.id,
      vistoriaId,
      grupo,
      ambienteId: ambienteId || null,
      ambiente,
      arquivo,
      nomeArquivo: arquivo.name,
      criadoEm: Date.now(),
    };
    await guardar(item);
    await atualizarAviso();
    enviarPendentes();
    return item.idCliente;
  }

  async function remover(idCliente) {
    await apagar(idCliente);
    await atualizarAviso();
  }

  async function vincularGrupo(grupo, ambienteId) {
    gruposCriados.set(grupo, ambienteId);
    for (const i of await listar()) {
      if (i.grupo === grupo && !i.ambienteId) {
        i.ambienteId = ambienteId;
        await guardar(i);
      }
    }
  }

  window.addEventListener("online", () => { atualizarAviso(); enviarPendentes(); });
  window.addEventListener("offline", atualizarAviso);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) enviarPendentes(); });
  setInterval(() => { if (corretorAtual) enviarPendentes(); }, 15000);

  return {
    adicionar,
    remover,
    vincularGrupo,
    enviarPendentes,
    atualizarAviso,
    contar: async (vistoriaId) => (await meusItens(vistoriaId)).length,
    temPendentes: () => totalPendente > 0,
    aoEnviarFoto: (fn) => ouvintes.foto.push(fn),
    aoCriarAmbiente: (fn) => ouvintes.ambiente.push(fn),
  };
})();

// ---------------------- Fotos: pré-visualização + carregamento autenticado ----------------------
// As fotos não ficam mais numa pasta pública: pra exibir a miniatura, a gente
// busca o arquivo via fetch autenticado e transforma num blob local (URL.
// createObjectURL). Isso é necessário porque uma tag <img src="..."> comum
// não consegue mandar o cabeçalho Authorization.

const MAX_FOTOS_POR_AMBIENTE = 30;
let fotosAtuais = [];
let ambienteAtualId = null;
let grupoAtual = novoId(); // identifica o ambiente em edição (evita duplicar no reenvio)
let editandoAmbienteExistente = false;

async function buscarUrlFotoAutenticada(fotoId) {
  const resp = await fetchAutenticado(`${API_BASE}/api/fotos/${fotoId}/arquivo`);
  const blob = await resp.blob();
  return URL.createObjectURL(blob);
}

async function renderizarFotosPreview() {
  const container = document.getElementById("fotos-preview");
  const contador = document.getElementById("fotos-contador");
  container.innerHTML = "";
  const badge = document.getElementById("photo-count");
  if (badge) badge.textContent = String(fotosAtuais.length);

  for (const foto of fotosAtuais) {
    const item = document.createElement("div");
    item.className = "foto-preview-item" + (foto.id ? "" : " is-pending");
    item.innerHTML = `<img alt="Foto do ambiente"><button type="button" title="Remover">×</button>${foto.id ? "" : '<span class="foto-pendente" title="Aguardando envio">⏳</span>'}`;
    const imgEl = item.querySelector("img");

    if (!foto.urlLocal && foto.id) {
      try {
        foto.urlLocal = await buscarUrlFotoAutenticada(foto.id);
      } catch (e) {
        console.error(e);
      }
    }
    if (foto.urlLocal) imgEl.src = foto.urlLocal;

    item.querySelector("button").addEventListener("click", async () => {
      if (!foto.id) {
        await FilaFotos.remover(foto.idCliente);
      } else {
        try {
          const resp = await fetchAutenticado(`${API_BASE}/api/fotos/${foto.id}`, { method: "DELETE" });
          if (!resp.ok) throw new Error("falha");
        } catch (e) {
          if (e.message !== "Não autenticado") appAlert("Não foi possível remover a foto agora. Verifique a conexão e tente de novo.");
          return;
        }
      }
      fotosAtuais = fotosAtuais.filter((f) => f !== foto);
      renderizarFotosPreview();
      renderizarListaAmbientes();
    });
    container.appendChild(item);
  }

  contador.textContent = `${fotosAtuais.length}/${MAX_FOTOS_POR_AMBIENTE} fotos`;
  contador.classList.toggle("cheio", fotosAtuais.length >= MAX_FOTOS_POR_AMBIENTE);
}
