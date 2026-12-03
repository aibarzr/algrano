// Editor de etiquetas: chips quitables sobre el campo `tags` (lista separada por comas).
// Sin JS el campo de texto plano sigue funcionando igual.
(function () {
  function normalize(raw) {
    return raw.trim().replace(/^#+/, "").trim();
  }

  function enhance(input) {
    if (input.dataset.enhanced) return;
    input.dataset.enhanced = "1";
    var tags = [];
    var seen = {};
    var wrap = document.createElement("div");
    wrap.className = "tag-editor";
    var list = document.createElement("span");
    list.className = "tag-editor-list";
    var entry = document.createElement("input");
    entry.type = "text";
    entry.className = "tag-editor-input";
    entry.id = input.id;
    entry.autocomplete = "off";
    entry.setAttribute("aria-label", "Añadir etiqueta");
    entry.placeholder = "Escribe y pulsa Intro o coma";
    input.removeAttribute("id");
    input.type = "hidden";
    wrap.append(list, entry);
    input.insertAdjacentElement("afterend", wrap);

    function render() {
      list.textContent = "";
      tags.forEach(function (tag) {
        var chip = document.createElement("span");
        chip.className = "chip chip-tag chip-edit";
        chip.appendChild(document.createTextNode("#" + tag));
        var x = document.createElement("button");
        x.type = "button";
        x.className = "chip-remove";
        x.setAttribute("aria-label", "Quitar etiqueta " + tag);
        x.textContent = "×";
        x.addEventListener("click", function () {
          remove(tag);
          entry.focus();
        });
        chip.appendChild(x);
        list.appendChild(chip);
      });
      input.value = tags.join(", ");
    }

    function add(raw) {
      raw.split(",").forEach(function (part) {
        var tag = normalize(part);
        var key = tag.toLowerCase();
        if (!tag || seen[key]) return;
        seen[key] = true;
        tags.push(tag);
      });
      render();
    }

    function remove(tag) {
      tags = tags.filter(function (t) { return t !== tag; });
      delete seen[tag.toLowerCase()];
      render();
    }

    function flush() {
      if (entry.value.trim()) add(entry.value);
      entry.value = "";
    }

    entry.addEventListener("keydown", function (e) {
      if (e.key === "Enter" || e.key === ",") {
        e.preventDefault();
        flush();
      } else if (e.key === "Backspace" && !entry.value && tags.length) {
        remove(tags[tags.length - 1]);
      }
    });
    entry.addEventListener("input", function () {
      if (entry.value.indexOf(",") >= 0) flush();
    });
    entry.addEventListener("blur", flush);
    wrap.addEventListener("click", function (e) {
      if (e.target === wrap || e.target === list) entry.focus();
    });
    if (input.form) input.form.addEventListener("submit", flush, true);

    function reset() {
      tags = [];
      seen = {};
      entry.value = "";
      add(input.value);
    }
    if (input.form) input.form.addEventListener("labels:reset", reset);

    add(input.value);
  }

  // "Cancelar": restaura los valores guardados, limpia el error y oculta el formulario.
  document.addEventListener("click", function (e) {
    var btn = e.target.closest && e.target.closest("[data-labels-cancel]");
    if (!btn || !btn.form) return;
    var form = btn.form;
    form.querySelectorAll("[data-original]").forEach(function (el) {
      el.value = el.dataset.original;
    });
    form.querySelectorAll("[aria-invalid]").forEach(function (el) {
      el.removeAttribute("aria-invalid");
      el.removeAttribute("aria-describedby");
    });
    var err = form.querySelector(".callout-error");
    if (err) err.remove();
    form.dispatchEvent(new Event("labels:reset"));
    form.hidden = true;
  });

  function init(root) {
    (root || document).querySelectorAll("input[data-tag-input]").forEach(enhance);
  }

  init();
  document.addEventListener("DOMContentLoaded", function () { init(); });
  document.addEventListener("htmx:load", function (e) { init(e.target); });
})();
