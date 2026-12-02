// Reproductor de YouTube (API IFrame) y pestañas de la página de vídeo.
(function () {
  var holder = document.getElementById("player");
  var player = null;
  var ready = false;

  function seek(seconds) {
    player.seekTo(seconds, true);
    player.playVideo();
    holder.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  document.addEventListener("click", function (event) {
    var link = event.target.closest && event.target.closest("a.ts[data-seconds]");
    if (!link || !ready || event.metaKey || event.ctrlKey || event.shiftKey || event.button) return;
    event.preventDefault();
    seek(parseInt(link.dataset.seconds, 10) || 0);
  });

  if (holder) {
    window.onYouTubeIframeAPIReady = function () {
      player = new YT.Player("player", {
        videoId: holder.dataset.videoId,
        host: "https://www.youtube-nocookie.com",
        playerVars: { rel: 0, playsinline: 1 },
        events: { onReady: function () { ready = true; } },
      });
    };
    var script = document.createElement("script");
    script.src = "https://www.youtube.com/iframe_api";
    script.async = true;
    document.head.appendChild(script);
  }

  var tabs = document.querySelectorAll(".lib-tabs [role=tab]");
  tabs.forEach(function (tab) {
    tab.addEventListener("click", function () {
      tabs.forEach(function (other) {
        var on = other === tab;
        other.setAttribute("aria-selected", on ? "true" : "false");
        document.getElementById(other.getAttribute("aria-controls")).hidden = !on;
      });
    });
  });
})();
