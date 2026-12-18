const MUSIC_TABS = [
  "https://music.youtube.com/*",
  "https://youtube.com/*",
  "https://*.youtube.com/*",
  "https://open.spotify.com/*",
  "https://music.yandex.ru/*",
  "https://music.yandex.com/*"
];

function isPanelSender(sender) {
  try {
    const url = new URL(sender.url || "");
    return url.protocol === "http:" &&
      (url.hostname === "127.0.0.1" || url.hostname === "localhost") &&
      url.port === "8765";
  } catch {
    return false;
  }
}

function queryMusicTabs() {
  return new Promise((resolve, reject) => {
    chrome.tabs.query({ url: MUSIC_TABS }, tabs => {
      const error = chrome.runtime.lastError;
      if (error) reject(new Error(error.message));
      else resolve(tabs);
    });
  });
}

function sendToTab(tabId, message) {
  return new Promise(resolve => {
    chrome.tabs.sendMessage(tabId, message, response => {
      const error = chrome.runtime.lastError;
      resolve(error ? null : response || null);
    });
  });
}

async function readPlayers() {
  const tabs = await queryMusicTabs();
  const states = await Promise.all(tabs.filter(tab => Number.isInteger(tab.id)).map(async tab => {
    const response = await sendToTab(tab.id, { type: "netpanel:state" });
    return response && response.state ? { ...response.state, tabId: tab.id } : null;
  }));
  return states.filter(Boolean);
}

async function controlPlayer(message) {
  const tabId = Number(message.tabId);
  const allowedCommands = new Set(["play-pause", "previous", "next", "seek", "volume"]);
  if (!Number.isInteger(tabId) || !allowedCommands.has(message.command)) {
    return { ok: false, error: "Неверная команда плеера." };
  }

  const tabs = await queryMusicTabs();
  if (!tabs.some(tab => tab.id === tabId)) {
    return { ok: false, error: "Вкладка с музыкой больше не открыта." };
  }

  return await sendToTab(tabId, {
    type: "netpanel:control",
    command: message.command,
    value: message.value
  }) || { ok: false, error: "Музыкальная страница не ответила." };
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (!message || message.source !== "netpanel-panel" || !isPanelSender(sender)) return false;

  if (message.action === "query") {
    readPlayers().then(
      items => sendResponse({ ok: true, available: true, items }),
      () => sendResponse({ ok: false, available: true, error: "Не удалось прочитать музыкальные вкладки." })
    );
    return true;
  }

  if (message.action === "control") {
    controlPlayer(message).then(
      sendResponse,
      () => sendResponse({ ok: false, error: "Не удалось выполнить команду плеера." })
    );
    return true;
  }

  return false;
});
