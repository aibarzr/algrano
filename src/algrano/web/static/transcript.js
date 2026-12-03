// Transcripción por bloques: buscador con navegación entre coincidencias, filtro de pasajes
// citados y enlaces de ida y vuelta con la síntesis (página de vídeo).
(function () {
  var panel = document.getElementById("panel-transcripcion");
  if (!panel) return;
  var input = document.getElementById("transcript-q");
  var count = document.getElementById("transcript-count");
  var prevBtn = document.getElementById("transcript-prev");
  var nextBtn = document.getElementById("transcript-next");
  var citedOnly = document.getElementById("transcript-cited-only");
  var blocks = Array.prototype.slice.call(panel.querySelectorAll(".tblock"));
  var segs = Array.prototype.slice.call(panel.querySelectorAll(".seg"));
  var originals = segs.map(function (seg) { return seg.textContent; });
  var marks = [];
  var current = -1;

  function flash(el) {
    el.classList.add("flash-hit");
    setTimeout(function () { el.classList.remove("flash-hit"); }, 1800);
  }

  // Mueve el foco al destino (tabindex="-1") sin provocar un segundo scroll.
  function focusEl(el) {
    if (!el) return;
    if (!el.hasAttribute("tabindex")) el.setAttribute("tabindex", "-1");
    el.focus({ preventScroll: true });
  }

  function render(node, original, query) {
    node.textContent = "";
    if (!query) {
      node.textContent = original;
      return;
    }
    var lower = original.toLowerCase();
    var pos = 0;
    var at;
    while ((at = lower.indexOf(query, pos)) !== -1) {
      node.appendChild(document.createTextNode(original.slice(pos, at)));
      var mark = document.createElement("mark");
      mark.textContent = original.slice(at, at + query.length);
      node.appendChild(mark);
      pos = at + query.length;
    }
    node.appendChild(document.createTextNode(original.slice(pos)));
  }

  function updateCount() {
    var query = input ? input.value.trim() : "";
    var has = marks.length > 0;
    if (prevBtn) prevBtn.disabled = !has;
    if (nextBtn) nextBtn.disabled = !has;
    if (!query) count.textContent = "";
    else if (!has) count.textContent = "0 coincidencias";
    else count.textContent = (current + 1) + " de " + marks.length;
  }

  function setCurrent(i, scroll) {
    if (current >= 0 && marks[current]) marks[current].classList.remove("current");
    current = i;
    if (i >= 0 && marks[i]) {
      marks[i].classList.add("current");
      if (scroll) marks[i].scrollIntoView({ block: "center" });
    }
    updateCount();
  }

  function filter() {
    var query = input ? input.value.trim().toLowerCase() : "";
    var only = !!(citedOnly && citedOnly.checked);
    segs.forEach(function (seg, i) { render(seg, originals[i], query); });
    blocks.forEach(function (block) {
      var hit = !query || !!block.querySelector("mark");
      var ok = !only || block.classList.contains("cited");
      block.hidden = !(hit && ok);
    });
    // Se cuentan coincidencias (no segmentos) y solo las de bloques visibles.
    marks = Array.prototype.slice.call(panel.querySelectorAll(".tblock:not([hidden]) mark"));
    current = -1;
    if (marks.length) setCurrent(0, false);
    else updateCount();
  }

  function step(delta) {
    if (!marks.length) return;
    setCurrent((current + delta + marks.length) % marks.length, true);
  }

  if (input) {
    input.addEventListener("input", filter);
    input.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && input.value) {
        event.stopPropagation();
        input.value = "";
        filter();
      } else if (event.key === "Enter") {
        event.preventDefault();
        step(event.shiftKey ? -1 : 1);
      }
    });
  }
  if (prevBtn) prevBtn.addEventListener("click", function () { step(-1); });
  if (nextBtn) nextBtn.addEventListener("click", function () { step(1); });
  if (citedOnly) citedOnly.addEventListener("change", filter);

  // Síntesis -> transcripción: llega al pasaje exacto y recuerda la cita de origen.
  document.addEventListener("click", function (event) {
    var src = event.target.closest && event.target.closest(".chip-src");
    if (!src) return;
    panel.dataset.fromCid = src.dataset.cid || "";
    var tab = document.getElementById("tab-transcripcion");
    if (tab) tab.click();
    var seg = document.getElementById("seg-" + src.dataset.seg);
    var block = seg && seg.closest(".tblock");
    if (!block) return;
    if (block.hidden) {
      if (input) input.value = "";
      if (citedOnly) citedOnly.checked = false;
      filter();
    }
    block.scrollIntoView({ block: "center" });
    focusEl(block);
    flash(block);
  });

  // Transcripción -> síntesis: a la cita concreta que enlazó aquí.
  panel.addEventListener("click", function (event) {
    var btn = event.target.closest && event.target.closest(".seg-back");
    if (!btn) return;
    var block = btn.closest(".tblock");
    var cites = ((block && block.dataset.cites) || "").split(" ").filter(Boolean);
    var from = panel.dataset.fromCid;
    var cid = from && cites.indexOf(from) >= 0 ? from : cites[0];
    var target = cid ? document.getElementById(cid) : null;
    var tab = document.getElementById("tab-resumen");
    if (tab) tab.click();
    if (!target) return;
    var dest = target.closest("p, li") || target;
    dest.scrollIntoView({ block: "center" });
    focusEl(dest);
    flash(dest);
  });

  // Navegación interna: llevar el foco al destino.
  document.addEventListener("click", function (event) {
    var a = event.target.closest && event.target.closest(".read-nav a");
    if (!a) return;
    var href = a.getAttribute("href") || "";
    var dest = href === "#transcripcion" ? panel : document.getElementById(href.slice(1));
    if (dest) setTimeout(function () { focusEl(dest); }, 0);
  });
  window.addEventListener("hashchange", function () {
    if (location.hash === "#transcripcion") setTimeout(function () { focusEl(panel); }, 0);
  });
})();
