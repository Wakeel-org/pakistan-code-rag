(function () {
  function initSourceTabs(root) {
    const scope = root || document;
    const tablists = scope.querySelectorAll(".source-tabs");
    tablists.forEach((tablist) => {
      const panels = tablist.parentElement?.querySelectorAll(".source-tab-panel");
      if (!panels) return;
      tablist.querySelectorAll("button[data-tab]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const name = btn.getAttribute("data-tab");
          tablist.querySelectorAll("button[data-tab]").forEach((b) => {
            b.classList.toggle("active", b === btn);
            b.setAttribute("aria-selected", b === btn ? "true" : "false");
          });
          panels.forEach((p) => {
            const on = p.getAttribute("data-panel") === name;
            p.hidden = !on;
            p.classList.toggle("active", on);
          });
          if (name === "graph") {
            const mini = scope.querySelector("#graph-mini");
            if (mini && !mini.dataset.loaded && typeof htmx !== "undefined") {
              const url = mini.getAttribute("data-graph-url");
              if (url) {
                mini.dataset.loaded = "1";
                htmx.ajax("GET", url, { target: mini, swap: "innerHTML" });
              }
            }
          }
        });
      });
    });
  }

  document.body.addEventListener("click", (e) => {
    const copyBtn = e.target.closest("[data-copy-citation]");
    if (copyBtn) {
      const text = copyBtn.getAttribute("data-copy-citation") || "";
      navigator.clipboard.writeText(text).catch(() => {});
    }
  });

  document.body.addEventListener("change", (e) => {
    const mode = e.target.closest("#query-mode");
    if (mode) {
      const btn = document.getElementById("ask-btn");
      if (btn) btn.textContent = mode.value === "search" ? "Search" : "Ask";
    }
  });

  document.body.addEventListener("htmx:afterSwap", (e) => {
    if (e.detail.target.id === "source-panel" || e.detail.target.closest?.("#source-panel")) {
      initSourceTabs(document.getElementById("source-panel"));
      highlightExcerptInPdf();
    }
    if (e.detail.target.id === "pin-toast") {
      e.detail.target.classList.remove("pin-toast-hidden");
      window.setTimeout(() => e.detail.target.classList.add("pin-toast-hidden"), 4000);
    }
  });

  function highlightExcerptInPdf() {
    const excerpt = document.getElementById("source-excerpt");
    const frame = document.getElementById("source-pdf-frame");
    if (!excerpt || !frame) return;
    const snippet = (excerpt.textContent || "").trim().slice(0, 80);
    if (snippet.length < 20) return;
    frame.setAttribute("title", "Excerpt: " + snippet + "…");
  }

  initSourceTabs(document);
  const modeSel = document.getElementById("query-mode");
  if (modeSel) {
    const btn = document.getElementById("ask-btn");
    if (btn) btn.textContent = modeSel.value === "search" ? "Search" : "Ask";
  }

  const streamBtn = document.getElementById("stream-btn");
  if (streamBtn) {
    streamBtn.addEventListener("click", async () => {
      const form = document.getElementById("query-form");
      const mode = document.getElementById("query-mode");
      if (!form || (mode && mode.value !== "ask")) {
        alert("Streaming is available in Ask mode only.");
        return;
      }
      const panel = document.getElementById("answer-panel");
      if (!panel) return;
      panel.innerHTML = '<div class="loading-bar">Streaming answer…</div>';
      const fd = new FormData(form);
      try {
        const res = await fetch("/research/stream", { method: "POST", body: fd });
        if (!res.ok) throw new Error(await res.text());
        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let answerHtml = '<h2 class="panel-title">Answer <span class="badge">streaming</span></h2><div class="answer-body" id="answer-text">';
        let citations = [];
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          const chunk = decoder.decode(value, { stream: true });
          for (const line of chunk.split("\n")) {
            if (!line.startsWith("data: ")) continue;
            try {
              const ev = JSON.parse(line.slice(6));
              if (ev.type === "token") {
                answerHtml += ev.content.replace(/</g, "&lt;");
                panel.innerHTML = answerHtml + "</div>";
              } else if (ev.type === "done") {
                citations = ev.citations || [];
              } else if (ev.type === "error") {
                throw new Error(ev.message);
              }
            } catch (e) {
              if (e instanceof SyntaxError) continue;
              throw e;
            }
          }
        }
        panel.innerHTML =
          answerHtml +
          '</div><p class="empty-state" style="padding:1rem;">Stream complete — use Ask for full citation panel.</p>';
      } catch (err) {
        panel.innerHTML =
          '<div class="alert-banner">Stream failed: ' +
          String(err.message || err).replace(/</g, "&lt;") +
          "</div>";
      }
    });
  }
})();
