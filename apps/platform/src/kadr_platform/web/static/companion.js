(() => {
  const root = document.getElementById("companion");
  const label = document.getElementById("companion-state");
  if (!root || !label) return;
  const origin = window.location.origin;
  let heard = false;
  window.addEventListener("message", (event) => {
    if (event.source !== window || event.origin !== origin) return;
    const data = event.data || {};
    if (data.source !== "resana-overlay" || data.type !== "hello") return;
    heard = true;
    label.textContent = data.paired ? label.dataset.paired : label.dataset.ready;
  });
  window.postMessage({ source: "resana-web", type: "ping" }, origin);
  setTimeout(() => {
    if (!heard) label.textContent = label.dataset.missing;
  }, 1500);
  if (root.dataset.code) {
    window.postMessage({ source: "resana-web", type: "pair", core: root.dataset.core, code: root.dataset.code }, origin);
  }
})();
