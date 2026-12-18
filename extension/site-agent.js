function sourceName() {
  const host = location.hostname.toLowerCase();
  if (host === "music.youtube.com") return "YouTube Music";
  if (host.endsWith("youtube.com")) return "YouTube";
  if (host === "open.spotify.com") return "Spotify";
  return "Яндекс Музыка";
}

function firstText(selectors) {
  for (const selector of selectors) {
    const value = document.querySelector(selector)?.textContent?.trim();
    if (value) return value;
  }
  return "";
}

function mediaElement() {
  const media = Array.from(document.querySelectorAll("audio,video"))
    .filter(element => element.currentSrc || element.src || element.readyState > 0);
  return media.find(element => !element.paused && !element.ended) || media[0] || null;
}

function trackDetails() {
  const media = mediaElement();
  if (!media) return null;

  const host = location.hostname.toLowerCase();
  const metadata = navigator.mediaSession?.metadata;
  let title = metadata?.title || "";
  let artist = metadata?.artist || "";
  if (!title && host === "music.youtube.com") {
    title = firstText(["ytmusic-player-bar .title", "ytmusic-player-bar .song-title"]);
  }
  if (!artist && host === "music.youtube.com") {
    artist = firstText(["ytmusic-player-bar .byline a", "ytmusic-player-bar .byline"]);
  }
  if (!title && host.endsWith("youtube.com")) {
    title = firstText(["h1.ytd-watch-metadata yt-formatted-string", "h1.title"]);
  }
  if (!artist && host.endsWith("youtube.com")) {
    artist = firstText(["ytd-channel-name a", "#owner #channel-name"]);
  }
  if (!title && location.hostname === "open.spotify.com") {
    title = firstText(['[data-testid="now-playing-widget"] [data-testid="context-item-link"]', '[data-testid="context-item-info-title"]']);
  }
  if (!artist && location.hostname === "open.spotify.com") {
    artist = firstText(['[data-testid="now-playing-widget"] [data-testid="context-item-info-subtitle"]', '[data-testid="context-item-info-subtitle"]']);
  }
  if (!title && location.hostname.includes("yandex.")) {
    title = firstText([".PlayerBarDesktop__title", ".track__title", ".d-track__name"]);
  }
  if (!artist && location.hostname.includes("yandex.")) {
    artist = firstText([".PlayerBarDesktop__artist", ".track__artists", ".d-track__artists"]);
  }
  if (!title) title = document.title.replace(/\s*[-|]\s*(YouTube Music|YouTube|Spotify|Яндекс Музыка).*$/i, "").trim();

  const buttons = navigationButtons();
  return {
    source: sourceName(),
    title: title || "Неизвестный трек",
    artist,
    currentTime: Number.isFinite(media.currentTime) ? media.currentTime : 0,
    duration: Number.isFinite(media.duration) ? media.duration : 0,
    paused: media.paused,
    volume: Number.isFinite(media.volume) ? media.volume : 1,
    canSeek: Number.isFinite(media.duration) && media.duration > 0,
    canPrevious: !!buttons.previous,
    canNext: !!buttons.next
  };
}

function navigationButtons() {
  const host = location.hostname.toLowerCase();
  if (host === "music.youtube.com") {
    return {
      previous: document.querySelector(
        'ytmusic-player-bar #previous-button, ytmusic-player-bar button[aria-label*="previous" i], ytmusic-player-bar button[aria-label*="предыдущ" i]'
      ),
      next: document.querySelector(
        'ytmusic-player-bar #next-button, ytmusic-player-bar button[aria-label*="next" i], ytmusic-player-bar button[aria-label*="следующ" i]'
      )
    };
  }
  if (host.endsWith("youtube.com")) {
    return {
      previous: document.querySelector(".ytp-prev-button"),
      next: document.querySelector(".ytp-next-button")
    };
  }
  if (host === "open.spotify.com") {
    return {
      previous: document.querySelector('[data-testid="control-button-skip-back"]'),
      next: document.querySelector('[data-testid="control-button-skip-forward"]')
    };
  }
  return {
    previous: document.querySelector('button[aria-label*="Предыдущий"], button[aria-label*="Previous"]'),
    next: document.querySelector('button[aria-label*="Следующий"], button[aria-label*="Next"]')
  };
}

async function runControl(command, value) {
  const media = mediaElement();
  if (!media) return { ok: false, error: "На этой странице не найдено аудио." };

  if (command === "play-pause") {
    if (location.hostname.toLowerCase() === "music.youtube.com") {
      const button = document.querySelector(
        'ytmusic-player-bar #play-pause-button, ytmusic-player-bar button[aria-label*="play" i], ytmusic-player-bar button[aria-label*="pause" i], ytmusic-player-bar button[aria-label*="воспроиз" i], ytmusic-player-bar button[aria-label*="пауз" i]'
      );
      if (button) {
        button.click();
        return { ok: true };
      }
    }
    if (media.paused) {
      try {
        await media.play();
        return { ok: true };
      } catch {
        return { ok: false, error: "Сайт не разрешил начать воспроизведение." };
      }
    }
    media.pause();
    return { ok: true };
  }
  if (command === "seek") {
    if (!Number.isFinite(media.duration) || media.duration <= 0) {
      return { ok: false, error: "Перемотка недоступна для этой записи." };
    }
    const requestedTime = Number(value);
    if (!Number.isFinite(requestedTime)) return { ok: false, error: "Неверная позиция воспроизведения." };
    media.currentTime = Math.max(0, Math.min(media.duration, requestedTime));
    return { ok: true };
  }
  if (command === "volume") {
    const requestedVolume = Number(value);
    if (!Number.isFinite(requestedVolume)) return { ok: false, error: "Неверный уровень громкости." };
    media.volume = Math.max(0, Math.min(1, requestedVolume));
    return { ok: true };
  }
  if (command === "previous" || command === "next") {
    const button = navigationButtons()[command];
    if (!button) return { ok: false, error: "Переключение трека на этой странице недоступно." };
    button.click();
    return { ok: true };
  }
  return { ok: false, error: "Неизвестная команда плеера." };
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (!message || typeof message.type !== "string" || !message.type.startsWith("netpanel:")) return false;
  if (message.type === "netpanel:state") {
    sendResponse({ state: trackDetails() });
    return false;
  }
  if (message.type === "netpanel:control") {
    runControl(message.command, message.value).then(sendResponse);
    return true;
  }
  return false;
});
