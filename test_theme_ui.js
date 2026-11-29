const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const page = fs.readFileSync('static\\index.html', 'utf8');
const themeCode = page.split('/* theme */')[1].split('setInterval(()=>{')[0];
const tick = () => new Promise(resolve => setImmediate(resolve));

function panel({server = {}, local = new Map(), lite = false, load, post} = {}) {
  const styles = {}, elements = {}, inputs = [], posts = [], alerts = [];
  const element = id => elements[id] ||= {style: {}, value: '', textContent: '', innerHTML: '',
    addEventListener(type, fn) { this[type] = fn; }};
  const context = {
    Blob, LITE: lite, navigator: {}, console, FileReader: class {},
    document: {documentElement: {style: {setProperty(k, v) { styles[k] = v; }}},
      querySelectorAll: () => inputs},
    $: element, fit() {},
    localStorage: {getItem: key => local.get(key) ?? null, setItem: (key, value) => local.set(key, value),
      removeItem: key => local.delete(key)},
    j: () => load ? load() : Promise.resolve(server),
    fetch: async (url, options) => {
      if (url === '/api/theme') {
        const value = JSON.parse(options.body); posts.push(value);
        if (post) return post(value);
        Object.assign(server, value);
        return {ok: true, json: async () => ({ok: true})};
      }
      if (url === '/api/bgupload') return {ok: true, json: async () => ({url: '/bg/custom.webp'})};
      throw new Error('unexpected URL');
    },
    prompt() { return context.promptValue; }, alert: message => alerts.push(message)
  };
  vm.createContext(context);
  vm.runInContext(themeCode, context);
  return {context, styles, elements, posts, local, server, alerts};
}

(async () => {
  const p = panel();
  await tick();
  for (const [name, accent] of [['Ночь', '#0078d4'], ['VK Dark', '#5181b8'], ['AMOLED', '#3ddc84'],
    ['Неон', '#ff2bd6'], ['Закат', '#ff7a45'], ['Мята', '#14b8a6'], ['Светлая', '#0067c0']]) {
    p.context.setPreset(name); await tick();
    assert.equal(p.styles['--accent'], accent);
    assert.equal(p.styles['--bgimg'], 'none', `${name}: image must not cover preset colors`);
    await p.context.saveTheme();
    assert.equal(p.server.accent, accent);
  }
  const reloaded = panel({server: p.server});
  await tick();
  assert.equal(reloaded.styles['--accent'], '#0067c0', 'server theme restored on reload');

  p.context.promptValue = JSON.stringify({accent:'#abcdef', bgurl:'/bg/custom.webp'});
  p.context.importTheme(); await p.context.saveTheme();
  assert.equal(p.server.accent, '#abcdef');
  assert.match(p.styles['--bgimg'], /custom.webp/);
  const lite = panel({server: p.server, lite: true}); await tick();
  assert.match(lite.styles['--bgimg'], /custom.webp/, 'background is visible in HTTP lite mode');

  p.elements.bgfile.change({target: {files: [{name:'wall.webp'}], value:'wall.webp'}});
  await tick(); await tick();
  await p.context.saveTheme();
  assert.equal(p.server.bgurl, '/bg/custom.webp');
  assert.equal(p.elements.bgfile.value, '');

  let resolveLoad;
  const delayed = panel({load: () => new Promise(resolve => { resolveLoad = resolve; })});
  delayed.context.setPreset('Неон'); await tick();
  resolveLoad({accent:'#000000'}); await tick();
  assert.equal(delayed.styles['--accent'], '#ff2bd6', 'late initial load must not overwrite edits');

  let release;
  const queued = panel({post: () => new Promise(resolve => { release = resolve; })});
  await tick();
  queued.context.setPreset('Неон'); queued.context.saveTheme(); queued.context.setPreset('Мята');
  assert.equal(queued.posts.length, 1, 'saves are serialized');
  release({ok:true, json:async()=>({ok:true})}); await tick();
  assert.match(queued.elements['theme-status'].textContent, /новые изменения не сохранены/);
  queued.context.saveTheme();
  assert.equal(queued.posts[1].accent, '#14b8a6');
  release({ok:true, json:async()=>({ok:true})}); await tick();
  assert.equal(queued.local.has('theme.draft.v1'), false);

  const failed = panel({post: async () => { throw new Error('offline'); }});
  await tick(); failed.context.setPreset('Неон'); await failed.context.saveTheme();
  assert.ok(failed.local.get('theme.draft.v1'));
  assert.match(failed.elements['theme-status'].textContent, /не сохранена/);
  const retried = panel({local:failed.local, server:{accent:'#123456'}}); await tick();
  assert.equal(retried.server.accent, '#123456', 'stale draft must not overwrite newer server state');
  assert.equal(retried.styles['--accent'], '#123456');
  retried.context.restoreThemeDraft(); await retried.context.saveTheme();
  assert.equal(retried.server.accent, '#ff2bd6');
  assert.equal(retried.local.has('theme.draft.v1'), false);

  const legacy = panel({local:new Map([['theme',JSON.stringify({accent:'#ff2bd6'})],['theme.pending','1']]),server:{accent:'#123456'}});
  await tick(); assert.equal(legacy.server.accent,'#123456');assert.equal(legacy.styles['--accent'],'#123456');
  assert.equal(legacy.elements['theme-restore'].hidden,false);

  const badLocal = panel({local:new Map([['theme','invalid JSON']]), server:{accent:'#123456'}});
  await tick();
  assert.equal(badLocal.styles['--accent'], '#123456');
  console.log('Theme UI checks passed');
})().catch(error => { console.error(error); process.exitCode = 1; });
