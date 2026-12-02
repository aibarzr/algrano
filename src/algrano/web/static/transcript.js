// Buscador de la transcripción y enlaces de vuelta a la síntesis (página de vídeo).
(function () {
  var panel = document.getElementById("panel-transcripcion");
  if (!panel) return;
  var input = document.getElementById("transcript-q");
  var count = document.getElementById("transcript-count");
  var segs = Array.prototype.slice.call(panel.querySelectorAll(".seg"));
  var originals = segs.map(function (seg) {
    var text = seg.querySelector(".seg-text");
    return text ? text.textContent : "";
  });

  function render(seg, original, query) {
    var node = seg.querySelector(".seg-text");
    if (!node) return false;
    node.textContent = "";
    if (!query) {
      node.textContent = original;
      return true;
    }
    var lower = original.toLowerCase();
    var pos = 0;
    var found = false;
    var at;
    while ((at = lower.indexOf(query, pos)) !== -1) {
      found = true;
      node.appendChild(document.createTextNode(original.slice(pos, at)));
      var mark = document.createElement("mark");
      mark.textContent = original.slice(at, at + query.length);
      node.appendChild(mark);
      pos = at + query.length;
    }
    node.appendChild(document.createTextNode(original.slice(pos)));
    return found;
  }

  function filter() {
    var query = input.value.trim().toLowerCase();
    var matches = 0;
    segs.forEach(function (seg, i) {
      var found = render(seg, originals[i], query);
      seg.hidden = !!query && !found;
      if (query && found) matches += 1;
    });
    if (!query) count.textContent = "";
    else count.textContent = matches === 1 ? "1 coincidencia" : matches + " coincidencias";
  }

  if (input) {
    input.addEventListener("input", filter);
    input.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && input.value) {
        event.stopPropagation();
        input.value = "";
        filter();
      }
    });
  }

  panel.addEventListener("click", function (event) {
    var btn = event.target.closest && event.target.closest(".seg-back");
    if (!btn) return;
    var target = document.querySelector('#panel-resumen .chip-ts[data-seconds="' + btn.dataset.seconds + '"]');
    var tab = document.getElementById("tab-resumen");
    if (tab) tab.click();
    if (!target) return;
    var block = target.closest("p, li") || target;
    block.scrollIntoView({ block: "center" });
    block.classList.add("flash-hit");
    setTimeout(function () { block.classList.remove("flash-hit"); }, 1800);
  });
})();
