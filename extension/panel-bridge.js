const NETPANEL_ORIGINS = new Set([
  "http://127.0.0.1:8765",
  "http://localhost:8765"
]);

window.addEventListener("message", event => {
  if (event.source !== window || !NETPANEL_ORIGINS.has(event.origin)) return;
  const request = event.data;
  if (!request || request.channel !== "netpanel-music" || request.source !== "page") return;
  if (request.action !== "query" && request.action !== "control") return;

  chrome.runtime.sendMessage({
    source: "netpanel-panel",
    action: request.action,
    tabId: request.tabId,
    command: request.command,
    value: request.value
  }, response => {
    const error = chrome.runtime.lastError;
    const result = error
      ? { ok: false, available: false, error: "Расширение не подключено." }
      : response || { ok: false, available: false, error: "Расширение не ответило." };
    window.postMessage({
      channel: "netpanel-music",
      source: "bridge",
      requestId: request.requestId,
      result
    }, event.origin);
  });
});
