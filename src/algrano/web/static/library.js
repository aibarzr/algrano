// Biblioteca: filtro de texto sobre la lista de etiquetas del catálogo (mejora progresiva).
(function () {
  function reveal() {
    document.querySelectorAll("input[data-chip-filter][hidden]").forEach(function (i) {
      i.hidden = false;
    });
  }
  document.addEventListener("input", function (e) {
    var input = e.target.closest && e.target.closest("input[data-chip-filter]");
    if (!input) return;
    var needle = input.value.trim().toLowerCase().replace(/^#/, "");
    document.querySelectorAll(input.dataset.chipFilter + " [data-chip-text]").forEach(function (c) {
      c.hidden = needle !== "" && c.dataset.chipText.toLowerCase().indexOf(needle) === -1;
    });
  });
  document.addEventListener("htmx:afterSwap", reveal);
  reveal();
})();
