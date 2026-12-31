// Runs docs/assets/web/visit-v1.js in fake browsers against the real visit_ and
// visits_ of Code.gs, and prints what each browser shows. Used by test_web.py.
const fs = require('fs'), path = require('path'), vm = require('vm');
const root = path.join(__dirname, '..');
const page = fs.readFileSync(path.join(root, 'docs/assets/web/visit-v1.js'), 'utf8');
const code = fs.readFileSync(path.join(root, 'apps_script/Code.gs'), 'utf8');

function server() {
  const props = {}, cache = {};
  const ctx = vm.createContext({
    PropertiesService: { getScriptProperties: () => ({
      getProperty: (k) => (k in props ? props[k] : null),
      setProperty: (k, v) => { props[k] = v; } }) },
    CacheService: { getScriptCache: () => ({ get: (k) => cache[k] || null, put: (k, v) => { cache[k] = v; } }) },
    LockService: { getScriptLock: () => ({ tryLock: () => true, releaseLock: () => {} }) },
    ContentService: { MimeType: { JSON: 'json' },
      createTextOutput: (s) => ({ body: s, setMimeType() { return this; } }) },
    HtmlService: { createHtmlOutput: () => ({ body: '<p>html</p>', setTitle() { return this; }, addMetaTag() { return this; } }) },
  });
  vm.runInContext(code, ctx);
  return { props, sent: [], old: false,
    post(action) {
      this.sent.push(action);
      if (this.old && action !== 'visit') return '<p>html</p>'; // the version before visits_
      return ctx.doPost({ parameter: { action } }).body;
    } };
}

async function open(srv, store, now) {
  const b = { textContent: '' };
  const el = { hidden: true, querySelector: () => b, getAttribute: () => 'https://x.test/exec' };
  class At extends Date { static now() { return now; } }
  vm.runInNewContext(page, {
    document: { querySelector: () => el }, Date: At, URLSearchParams, JSON, Number,
    localStorage: { getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = v; } },
    fetch: async (_, o) => { const s = srv.post(o.body.get('action')); return { json: async () => JSON.parse(s) }; },
  });
  await new Promise((r) => setTimeout(r, 5));
  return el.hidden ? null : b.textContent;
}

(async () => {
  const day = Date.UTC(2026, 11, 31, 3), srv = server(), phone = {}, pc = {}, out = {};
  out.first = await open(srv, phone, day);
  srv.props.VISITS = '41';
  out.pc = await open(srv, pc, day);
  out.again = await open(srv, phone, day + 1000);
  out.count = srv.props.VISITS;
  out.sent = srv.sent.slice();
  out.nextDay = await open(srv, phone, day + 24 * 3600 * 1000);
  srv.old = true;
  out.oldServer = await open(srv, phone, day + 24 * 3600 * 1000 + 1000);
  console.log(JSON.stringify(out));
})();
