// Biblioteca: diálogo de filtros y filtro de texto sobre la lista de etiquetas del catálogo (mejora progresiva).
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
  document.addEventListener("click", function (e) {
    // [data-open-dialog="id"] abre ese <dialog>; se busca al hacer clic porque htmx reemplaza #lib-body.
    var opener = e.target.closest && e.target.closest("[data-open-dialog]");
    if (opener) {
      var dlg = document.getElementById(opener.dataset.openDialog);
      if (dlg && dlg.showModal) dlg.showModal();
      return;
    }
    // Clic en el fondo (fuera de la caja del diálogo) lo cierra.
    if (e.target.matches && e.target.matches("dialog.label-dialog[open]")) {
      var r = e.target.getBoundingClientRect();
      if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) e.target.close();
    }
  });
  document.addEventListener("htmx:afterSwap", reveal);
  reveal();
})();
