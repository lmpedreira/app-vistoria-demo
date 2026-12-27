// ---------------------- Diálogos do app (no lugar de alert / confirm / prompt) ----------------------
// Usam o mesmo visual dos outros modais (.modal-fundo / .modal-caixa).
//   appAlert(texto, {titulo, ok})                 -> Promise<void>
//   appConfirm(texto, {titulo, ok, cancelar, perigo}) -> Promise<boolean>
//   appPrompt(texto, {titulo, ok, tipo, minimo, valor, somenteLeitura}) -> Promise<string|null>
(function () {
  function abrirDialogo({ titulo, texto, campo, ok, cancelar, perigo }) {
    return new Promise((resolve) => {
      const anterior = document.activeElement;
      const fundo = document.createElement("div");
      fundo.className = "modal-fundo modal-fundo--dialogo";
      const caixa = document.createElement("form");
      caixa.className = "modal-caixa";
      caixa.setAttribute("role", "alertdialog");
      caixa.setAttribute("aria-modal", "true");

      const id = "dlg-" + Math.random().toString(36).slice(2, 8);
      if (titulo) {
        const h = document.createElement("h2");
        h.id = id + "-t";
        h.textContent = titulo;
        caixa.appendChild(h);
        caixa.setAttribute("aria-labelledby", h.id);
      }
      const p = document.createElement("p");
      p.id = id + "-p";
      p.textContent = texto;
      p.style.whiteSpace = "pre-line";
      caixa.appendChild(p);
      caixa.setAttribute("aria-describedby", p.id);

      let input = null;
      let erro = null;
      if (campo) {
        const rotulo = document.createElement("label");
        rotulo.className = "login-field modal-campo";
        input = document.createElement("input");
        input.type = campo.tipo || "text";
        input.value = campo.valor || "";
        input.readOnly = !!campo.somenteLeitura;
        input.autocomplete = campo.tipo === "password" ? "new-password" : "off";
        input.setAttribute("aria-label", titulo || texto);
        rotulo.appendChild(input);
        caixa.appendChild(rotulo);
        erro = document.createElement("p");
        erro.className = "login-error";
        erro.setAttribute("role", "alert");
        erro.hidden = true;
        caixa.appendChild(erro);
      }

      const acoes = document.createElement("div");
      acoes.className = "modal-acoes";
      let btnCancelar = null;
      if (cancelar) {
        btnCancelar = document.createElement("button");
        btnCancelar.type = "button";
        btnCancelar.className = "btn";
        btnCancelar.textContent = cancelar;
        acoes.appendChild(btnCancelar);
      }
      const btnOk = document.createElement("button");
      btnOk.type = "submit";
      btnOk.className = "btn " + (perigo ? "btn--perigo" : "btn--primary");
      btnOk.textContent = ok;
      acoes.appendChild(btnOk);
      caixa.appendChild(acoes);
      fundo.appendChild(caixa);
      document.body.appendChild(fundo);

      function fechar(valor) {
        document.removeEventListener("keydown", aoTeclar, true);
        fundo.remove();
        if (anterior && anterior.focus) { try { anterior.focus(); } catch (_) {} }
        resolve(valor);
      }
      function cancelarDialogo() { fechar(campo ? null : false); }
      function aoTeclar(ev) {
        if (ev.key === "Escape") { ev.preventDefault(); ev.stopPropagation(); cancelarDialogo(); }
        else if (ev.key === "Tab") {
          const foco = [...caixa.querySelectorAll("button, input")].filter((e) => !e.disabled);
          if (!foco.length) return;
          const primeiro = foco[0], ultimo = foco[foco.length - 1];
          if (ev.shiftKey && document.activeElement === primeiro) { ev.preventDefault(); ultimo.focus(); }
          else if (!ev.shiftKey && document.activeElement === ultimo) { ev.preventDefault(); primeiro.focus(); }
        }
      }
      document.addEventListener("keydown", aoTeclar, true);

      caixa.addEventListener("submit", (ev) => {
        ev.preventDefault();
        if (!input) { fechar(true); return; }
        if (campo.somenteLeitura) { fechar(input.value); return; }
        const v = input.value;
        if (campo.minimo && v.length < campo.minimo) {
          erro.textContent = `Use pelo menos ${campo.minimo} caracteres.`;
          erro.hidden = false;
          input.focus();
          return;
        }
        fechar(v);
      });
      if (btnCancelar) btnCancelar.addEventListener("click", cancelarDialogo);
      // Em alertas simples, tocar fora também fecha; em confirmações, só os botões decidem.
      fundo.addEventListener("click", (ev) => { if (ev.target === fundo && !cancelar) cancelarDialogo(); });

      // Foco: no campo, ou no botão mais seguro (Cancelar em ações perigosas).
      setTimeout(() => {
        if (input) { input.focus(); if (campo.somenteLeitura) input.select(); }
        else if (perigo && btnCancelar) btnCancelar.focus();
        else btnOk.focus();
      }, 0);
    });
  }

  window.appAlert = (texto, opcoes = {}) =>
    abrirDialogo({ titulo: opcoes.titulo, texto, ok: opcoes.ok || "Entendi" }).then(() => undefined);

  window.appConfirm = (texto, opcoes = {}) =>
    abrirDialogo({
      titulo: opcoes.titulo,
      texto,
      ok: opcoes.ok || "Sim",
      cancelar: opcoes.cancelar || "Cancelar",
      perigo: !!opcoes.perigo,
    });

  window.appPrompt = (texto, opcoes = {}) =>
    abrirDialogo({
      titulo: opcoes.titulo,
      texto,
      campo: { tipo: opcoes.tipo, minimo: opcoes.minimo, valor: opcoes.valor, somenteLeitura: opcoes.somenteLeitura },
      ok: opcoes.ok || "Confirmar",
      cancelar: opcoes.somenteLeitura ? null : (opcoes.cancelar || "Cancelar"),
    });
})();

// ---------------------- Botão em andamento ----------------------
// Troca o texto do botão (ex.: "Gerando laudo…"), desativa contra toque duplo e devolve a função que desfaz.
window.iniciarProgresso = function (botao, texto) {
  if (!botao) return () => {};
  const original = botao.innerHTML;
  botao.disabled = true;
  botao.setAttribute("aria-busy", "true");
  botao.innerHTML = '<span class="btn-giro" aria-hidden="true"></span><span></span>';
  botao.lastElementChild.textContent = texto;
  return function parar() {
    botao.innerHTML = original;
    botao.disabled = false;
    botao.removeAttribute("aria-busy");
  };
};
