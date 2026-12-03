// Mini-reproductor de YouTube (API IFrame) y pestañas/diálogo de la página de vídeo.
(function () {
  var root = document.getElementById("video-root");
  var mini = null;
  var player = null;
  var pending = null;
  var apiRequested = false;
  var lastChip = null;
  var miniLink = null;

  function timedUrl(seconds) {
    var base = root.dataset.url || "";
    return base + (base.indexOf("?") >= 0 ? "&" : "?") + "t=" + seconds + "s";
  }

  function setMiniTime(seconds) {
    if (miniLink) miniLink.href = timedUrl(seconds);
  }

  function markActive(link) {
    if (lastChip) lastChip.classList.remove("active");
    lastChip = link;
    link.classList.add("active");
  }

  function createPlayer() {
    player = new YT.Player("mini-frame", {
      videoId: root.dataset.videoId,
      host: "https://www.youtube-nocookie.com",
      playerVars: { rel: 0, playsinline: 1, autoplay: 1, start: pending || 0 },
      events: {
        onReady: function (e) {
          e.target.seekTo(pending || 0, true);
          e.target.playVideo();
        },
      },
    });
  }

  function loadApi() {
    if (window.YT && window.YT.Player) return createPlayer();
    window.onYouTubeIframeAPIReady = createPlayer;
    if (apiRequested) return;
    apiRequested = true;
    var script = document.createElement("script");
    script.src = "https://www.youtube.com/iframe_api";
    script.async = true;
    document.head.appendChild(script);
  }

  function closeMini() {
    var el = mini, p = player;
    mini = null;
    player = null;
    document.body.classList.remove("has-mini-player");
    if (lastChip) lastChip.classList.remove("active");
    lastChip = null;
    miniLink = null;
    if (!el) return;
    if (p && p.pauseVideo) { try { p.pauseVideo(); } catch (e) {} }
    var frame = el.querySelector("#mini-frame");
    if (frame) frame.removeAttribute("id");
    var done = false;
    function finish() {
      if (done) return;
      done = true;
      if (p && p.destroy) { try { p.destroy(); } catch (e) {} }
      el.remove();
    }
    el.classList.add("closing");
    el.addEventListener("transitionend", function (e) { if (e.target === el && e.propertyName === "opacity") finish(); });
    setTimeout(finish, 220);
  }

  function openMini() {
    mini = document.createElement("div");
    mini.className = "mini-player";
    mini.setAttribute("role", "dialog");
    mini.setAttribute("aria-label", "Reproductor");
    var head = document.createElement("div");
    head.className = "mini-head";
    var title = document.createElement("span");
    title.className = "title";
    title.textContent = root.dataset.title || "";
    var ext = document.createElement("a");
    ext.className = "btn btn-icon btn-sm";
    ext.href = root.dataset.url;
    ext.target = "_blank";
    ext.rel = "noopener";
    ext.setAttribute("aria-label", "Abrir en YouTube");
    ext.innerHTML = '<svg class="icon" width="16" height="16"><use href="/static/icons.svg#i-external-link"/></svg>';
    var minimize = document.createElement("button");
    minimize.type = "button";
    minimize.className = "btn btn-icon btn-sm mini-minimize";
    minimize.setAttribute("aria-expanded", "true");
    minimize.setAttribute("aria-label", "Minimizar reproductor");
    minimize.innerHTML = '<svg class="icon" width="16" height="16"><use href="/static/icons.svg#i-chevron-down"/></svg>';
    minimize.addEventListener("click", function () {
      var collapsed = mini.classList.toggle("collapsed");
      minimize.setAttribute("aria-expanded", collapsed ? "false" : "true");
      minimize.setAttribute("aria-label", collapsed ? "Expandir reproductor" : "Minimizar reproductor");
    });
    var close = document.createElement("button");
    close.type = "button";
    close.className = "btn btn-icon btn-sm";
    close.setAttribute("aria-label", "Cerrar reproductor");
    close.innerHTML = '<svg class="icon" width="16" height="16"><use href="/static/icons.svg#i-x"/></svg>';
    close.addEventListener("click", closeMini);
    head.append(title, ext, minimize, close);
    var frame = document.createElement("div");
    frame.id = "mini-frame";
    frame.className = "mini-frame";
    miniLink = document.createElement("a");
    miniLink.className = "mini-open";
    miniLink.target = "_blank";
    miniLink.rel = "noopener";
    miniLink.innerHTML = '<svg class="icon" width="14" height="14" aria-hidden="true"><use href="/static/icons.svg#i-external-link"/></svg><span>Abrir este momento en YouTube</span>';
    mini.append(head, frame, miniLink);
    document.body.appendChild(mini);
    document.body.classList.add("has-mini-player");
    loadApi();
  }

  if (root) {
    document.addEventListener("click", function (event) {
      var link = event.target.closest && event.target.closest("a.chip-ts[data-seconds]");
      if (!link || event.metaKey || event.ctrlKey || event.shiftKey || event.button) return;
      event.preventDefault();
      var seconds = parseInt(link.dataset.seconds, 10) || 0;
      markActive(link);
      if (!mini) {
        pending = seconds;
        openMini();
      } else if (player && player.seekTo) {
        player.seekTo(seconds, true);
        player.playVideo();
      } else {
        pending = seconds;
      }
      setMiniTime(seconds);
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && mini && !document.querySelector("dialog[open]")) closeMini();
    });
  }

  var tabs = Array.prototype.slice.call(document.querySelectorAll(".tabs [role=tab]"));
  function selectTab(tab, focus, updateHash) {
    tabs.forEach(function (other) {
      var on = other === tab;
      other.setAttribute("aria-selected", on ? "true" : "false");
      other.tabIndex = on ? 0 : -1;
      document.getElementById(other.getAttribute("aria-controls")).hidden = !on;
    });
    if (focus) tab.focus();
    if (updateHash && history.replaceState) {
      var hash = tab === tabs[0] ? "" : "#" + tab.id.replace(/^tab-/, "");
      history.replaceState(null, "", location.pathname + location.search + hash);
    }
  }
  function tabFromHash() {
    var name = location.hash.replace(/^#/, "");
    return name ? document.getElementById("tab-" + name) : null;
  }
  if (tabs.length) {
    tabs.forEach(function (tab, i) {
      tab.addEventListener("click", function () { selectTab(tab, false, true); });
      tab.addEventListener("keydown", function (event) {
        var next = null;
        if (event.key === "ArrowRight") next = tabs[(i + 1) % tabs.length];
        else if (event.key === "ArrowLeft") next = tabs[(i - 1 + tabs.length) % tabs.length];
        else if (event.key === "Home") next = tabs[0];
        else if (event.key === "End") next = tabs[tabs.length - 1];
        if (!next) return;
        event.preventDefault();
        selectTab(next, true, true);
      });
    });
    var initial = tabFromHash();
    selectTab(tabs.indexOf(initial) >= 0 ? initial : tabs[0], false, false);
    window.addEventListener("hashchange", function () {
      var t = tabFromHash();
      if (t && tabs.indexOf(t) >= 0) selectTab(t, false, false);
    });
  }

  var dialog = document.getElementById("regen-dialog");
  var openBtns = Array.prototype.slice.call(document.querySelectorAll("[data-regen-open]"));
  var cancel = document.getElementById("regen-cancel");
  if (dialog && openBtns.length) {
    openBtns.forEach(function (openBtn) {
      openBtn.addEventListener("click", function () {
        var menu = openBtn.closest("details");
        if (menu) menu.open = false;
        if (dialog.showModal) dialog.showModal();
        else dialog.setAttribute("open", "");
      });
    });
    if (cancel) cancel.addEventListener("click", function () { dialog.close(); });
  }
})();
