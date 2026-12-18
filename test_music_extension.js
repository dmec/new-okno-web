const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const read = path => fs.readFileSync(path, 'utf8');

async function testBackground() {
  let onMessage;
  const tabs = [
    {id: 4, url: 'https://www.youtube.com/watch?v=track'},
    {id: 6, url: 'https://music.youtube.com/watch?v=track'},
    {id: 8, url: 'https://open.spotify.com/track/id'}
  ];
  const sent = [];
  const chrome = {
    runtime: {lastError: null, onMessage: {addListener: listener => { onMessage = listener; }}},
    tabs: {
      query(query, callback) {
        assert.ok(query.url.includes('https://music.youtube.com/*'));
        callback(tabs);
      },
      sendMessage(tabId, message, callback) {
        sent.push({tabId, message});
        callback(message.type === 'netpanel:state'
          ? {state: {source: tabId === 6 ? 'YouTube Music' : 'YouTube', title: 'Track', paused: false}}
          : {ok: true});
      }
    }
  };
  vm.runInNewContext(read('extension\\background.js'), {chrome, URL});
  const sender = {url: 'http://127.0.0.1:8765/'};
  const invoke = message => new Promise(resolve => {
    if (onMessage(message, sender, resolve) !== true) resolve(null);
  });

  const query = await invoke({source: 'netpanel-panel', action: 'query'});
  assert.equal(query.available, true);
  assert.equal(query.items.length, 3);
  assert.equal(query.items[0].tabId, 4);
  assert.equal(query.items[1].source, 'YouTube Music');
  const controlled = await invoke({
    source: 'netpanel-panel', action: 'control', tabId: 8, command: 'play-pause'
  });
  assert.equal(controlled.ok, true);
  const rejected = await invoke({
    source: 'netpanel-panel', action: 'control', tabId: 99, command: 'play-pause'
  });
  assert.equal(rejected.ok, false);
  assert.equal(onMessage({source: 'netpanel-panel', action: 'query'}, {url: 'https://example.test/'}, () => {}), false);
}

async function testSiteAgent() {
  let onMessage;
  let clicked = 0;
  const media = {
    currentSrc: 'blob:music',
    src: '',
    readyState: 4,
    paused: false,
    ended: false,
    currentTime: 12,
    duration: 120,
    volume: 0.6,
    async play() { this.paused = false; },
    pause() { this.paused = true; }
  };
  const nextButton = {click() { clicked++; }};
  const document = {
    title: 'Track - YouTube',
    querySelectorAll: () => [media],
    querySelector: selector => selector === '.ytp-next-button' ? nextButton : null
  };
  const chrome = {runtime: {onMessage: {addListener: listener => { onMessage = listener; }}}};
  const context = {
    chrome, document, location: {hostname: 'www.youtube.com'},
    navigator: {mediaSession: {metadata: {title: 'Track title', artist: 'Artist'}}}
  };
  vm.runInNewContext(read('extension\\site-agent.js'), context);
  const invoke = message => new Promise(resolve => {
    const keepAlive = onMessage(message, {}, resolve);
    if (keepAlive !== true) resolve(null);
  });

  const state = await invoke({type: 'netpanel:state'});
  assert.equal(state.state.source, 'YouTube');
  assert.equal(state.state.title, 'Track title');
  assert.equal(state.state.artist, 'Artist');
  assert.equal(state.state.canNext, true);
  await invoke({type: 'netpanel:control', command: 'play-pause'});
  assert.equal(media.paused, true);
  await invoke({type: 'netpanel:control', command: 'play-pause'});
  assert.equal(media.paused, false);
  await invoke({type: 'netpanel:control', command: 'seek', value: 500});
  assert.equal(media.currentTime, 120);
  await invoke({type: 'netpanel:control', command: 'volume', value: 0.25});
  assert.equal(media.volume, 0.25);
  await invoke({type: 'netpanel:control', command: 'next'});
  assert.equal(clicked, 1);

  for (const [hostname, expectedSource] of [
    ['music.youtube.com', 'YouTube Music'],
    ['open.spotify.com', 'Spotify'],
    ['music.yandex.ru', 'Яндекс Музыка']
  ]) {
    let siteListener;
    const siteChrome = {runtime: {onMessage: {addListener: listener => { siteListener = listener; }}}};
    vm.runInNewContext(read('extension\\site-agent.js'), {
      chrome: siteChrome,
      document,
      location: {hostname},
      navigator: {mediaSession: {metadata: {title: 'Track title', artist: 'Artist'}}}
    });
    const siteState = await new Promise(resolve => siteListener({type: 'netpanel:state'}, {}, resolve));
    assert.equal(siteState.state.source, expectedSource);
  }

  const youtubeMusicMedia = {...media, paused: false};
  let previousClicked = 0;
  let nextClicked = 0;
  let playPauseClicked = 0;
  const youtubeMusicDocument = {
    title: 'Fallback title - YouTube Music',
    querySelectorAll: () => [youtubeMusicMedia],
    querySelector: selector => {
      if (selector.includes('#previous-button')) return {click() { previousClicked++; }};
      if (selector.includes('#next-button')) return {click() { nextClicked++; }};
      if (selector.includes('#play-pause-button')) return {click() { playPauseClicked++; }};
      return null;
    }
  };
  let musicListener;
  const musicChrome = {runtime: {onMessage: {addListener: listener => { musicListener = listener; }}}};
  vm.runInNewContext(read('extension\\site-agent.js'), {
    chrome: musicChrome,
    document: youtubeMusicDocument,
    location: {hostname: 'music.youtube.com'},
    navigator: {mediaSession: {metadata: null}}
  });
  const musicState = await new Promise(resolve => musicListener({type: 'netpanel:state'}, {}, resolve));
  assert.equal(musicState.state.source, 'YouTube Music');
  assert.equal(musicState.state.title, 'Fallback title');
  assert.equal(musicState.state.canPrevious, true);
  assert.equal(musicState.state.canNext, true);
  const musicControl = command => new Promise(resolve => {
    musicListener({type: 'netpanel:control', command}, {}, resolve);
  });
  await musicControl('play-pause');
  await musicControl('previous');
  await musicControl('next');
  assert.equal(playPauseClicked, 1);
  assert.equal(previousClicked, 1);
  assert.equal(nextClicked, 1);
}

function testPanelBridge() {
  let onMessage;
  const posted = [];
  const window = {
    addEventListener(_type, listener) { onMessage = listener; },
    postMessage(data, targetOrigin) { posted.push({data, targetOrigin}); }
  };
  const chrome = {
    runtime: {lastError: null, sendMessage(message, callback) {
      assert.equal(message.source, 'netpanel-panel');
      callback({ok: true, available: true, items: []});
    }}
  };
  vm.runInNewContext(read('extension\\panel-bridge.js'), {window, chrome, location: {}});
  onMessage({source: window, origin: 'https://example.test', data: {channel: 'netpanel-music', source: 'page', action: 'query'}});
  assert.equal(posted.length, 0);
  onMessage({
    source: window,
    origin: 'http://127.0.0.1:8765',
    data: {channel: 'netpanel-music', source: 'page', action: 'query', requestId: 'test-1'}
  });
  assert.equal(posted.length, 1);
  assert.equal(posted[0].targetOrigin, 'http://127.0.0.1:8765');
  assert.equal(posted[0].data.requestId, 'test-1');
  assert.equal(posted[0].data.result.available, true);
}

(async () => {
  const manifest = JSON.parse(read('extension\\manifest.json'));
  assert.deepEqual(manifest.host_permissions, [
    'http://127.0.0.1:8765/*',
    'http://localhost:8765/*',
    'https://music.youtube.com/*',
    'https://youtube.com/*',
    'https://*.youtube.com/*',
    'https://open.spotify.com/*',
    'https://music.yandex.ru/*',
    'https://music.yandex.com/*'
  ]);
  assert.ok(manifest.content_scripts[1].matches.includes('https://music.youtube.com/*'));
  assert.equal((manifest.permissions || []).includes('tabs'), false, 'do not request broad tab access');
  await testBackground();
  await testSiteAgent();
  testPanelBridge();
  console.log('Music extension checks passed');
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
