(() => {
  const button = document.getElementById("health4");
  const dialog = document.getElementById("health-panel");
  let busy = false, misses = 0;
  async function refresh() {
    if (busy || document.hidden || !button.getClientRects().length) return;
    busy = true;
    try {
      const status = await apiFetch.get("/api/settings/runtime-status").catch(() => null);
      const fr = getLang() === "fr";
      const wait = fr ? "À vérifier" : "Check required";
      misses = status?.aria2_ok ? 0 : misses + 1;
      const critical = (status && !status.queue_running) || misses >= 3;
      const ok = status?.ok && !misses;
      button.firstElementChild.style.color = critical ? "#dc5757" : ok ? "#47a56e" : "#d09b36";
      button.title = "Services · " + (ok ? "OK" : wait);
      button.setAttribute("aria-label",button.title);
      document.getElementById("service-list").textContent = [
        "API · " + (status ? "OK" : wait),
        "aria2 · " + (status?.aria2_ok ? "OK" : wait),
        (fr ? "File" : "Queue") + " · " + (status?.queue_running && !status.queue_error ? "OK" : wait)
      ].join("\n");
    } finally { busy = false; }
  }
  button.onclick = () => { dialog.showModal(); refresh(); };
  document.getElementById("service-refresh").onclick = refresh;
  document.addEventListener("visibilitychange",refresh);
  let lastCheck=0;
  window.addEventListener("dm-category",()=>{
    if(button.getClientRects().length && Date.now()-lastCheck>15000){
      lastCheck=Date.now();
      refresh();
    }
  });
  refresh();
  setInterval(refresh,30000);
})();
