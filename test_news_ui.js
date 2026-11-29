const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const page = fs.readFileSync('static\\index.html', 'utf8');
const script = page.split('/* news */')[1].split('async function loadTop')[0];
const elements = {};
const storage = new Map();
const notifications = [];
const calls = [];
class Notification {
  static permission = 'granted';
  static async requestPermission() { return Notification.permission; }
  constructor(title, options) { notifications.push({title, ...options}); }
}
const context = {
  URL, Notification, window: {Notification}, LITE: false, settingsReady: true,
  newsSaving: false, newsLoading: false, newsReload: false, curTab: 'settings',
  cfg: {news_sources: [], news_notifications: false, unrelated: 'preserved'},
  localStorage: {
    getItem: key => storage.get(key) ?? null,
    setItem: (key, value) => storage.set(key, value),
    removeItem: key => storage.delete(key)
  },
  $: id => elements[id] ||= {value: '', textContent: '', innerHTML: '', classList: {toggle() {}}},
  esc: text => String(text).replace(/[&<>"]/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;'}[c])),
  renderCfg() {},
  setInterval() {},
  fetch: async (url, options) => {
    calls.push({url, options});
    if (url === '/api/settings') return {ok: true, json: async () => ({ok: true})};
    return {ok: true, json: async () => ({available: true, source: '<Source>', checked_at: '2026-01-01T10:00:00Z',
      items: [{id: 'one', title: '<Old>', url: 'https://example.com/story', published: null}]})};
  }
};
vm.createContext(context);
vm.runInContext(script, context);

(async () => {
  const first = {source: 'Source', items: [{id: 'old', title: 'Old'}]};
  context.rememberNews('https://example.com/', first);
  assert.equal(notifications.length, 0, 'first check must not notify old items');
  context.rememberNews('https://example.com/', first);
  assert.equal(notifications.length, 0, 'repeated checks must not notify');
  context.rememberNews('https://example.com/', {source: 'Source', items: [{id: 'new', title: 'New'}, ...first.items]});
  assert.equal(notifications.length, 1, 'new item must notify once');
  context.rememberNews('https://example.com/', {source: 'Source', items: [{id: 'new', title: 'New'}, ...first.items]});
  assert.equal(notifications.length, 1, 'new item must not notify twice');
  context.rememberNews('https://other.example/', first);
  assert.equal(notifications.length, 1, 'each new source needs its own baseline');

  context.$('news-url').value = 'http://example.com/';
  await context.addNewsSource();
  assert.equal(calls.length, 0, 'HTTP sources are rejected');
  context.$('news-url').value = 'https://example.com/';
  await context.addNewsSource();
  assert.equal(context.cfg.news_sources[0], 'https://example.com/');
  assert.equal(JSON.parse(calls[0].options.body).unrelated, 'preserved');
  await context.loadNews();
  assert.match(context.$('news-info').innerHTML, /&lt;Source&gt;/);
  assert.match(context.$('news-info').innerHTML, /&lt;Old&gt;/);
  assert.equal(notifications.length, 1, 'disabled notifications must stay silent');

  await context.toggleNewsNotifications();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(context.cfg.news_notifications, true);
  assert.equal(notifications.length, 1, 'enabling notifications establishes a new baseline');
  console.log('News UI checks passed');
})().catch(error => { console.error(error); process.exitCode = 1; });
