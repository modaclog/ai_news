// Runs apps_script/Code.gs with stand-ins for the Google services and Resend.
// argv: Code.gs, weekly.json, latest.json. Prints one JSON object of scenario results.
const fs = require('fs');
const vm = require('vm');
const crypto = require('crypto');
const [, , code, weeklyPath, latestPath] = process.argv;
const OWNER = 'owner@example.com';

function world(opts) {
  const o = Object.assign({ active: OWNER, resend: true, readers: 3, codes: {}, slow: 0 }, opts);
  const w = { mails: [], logs: [], keys: [], gmail: 0, slept: 0, tries: 0 };
  const props = { SHEET_ID: 'x', TOKEN_SECRET: 's3cret' };
  if (o.resend) props.RESEND_API_KEY = 're_test';
  w.props = props;
  const tabs = {};
  function Sheet() { this.rows = []; }
  Sheet.prototype = {
    getLastRow() { return this.rows.length; },
    appendRow(r) { this.rows.push(r.slice()); },
    deleteRow(n) { this.rows.splice(n - 1, 1); },
    getRange(a, b, c, d) {
      const rows = this.rows;
      if (typeof a === 'string') {
        return { setNumberFormat() {}, createTextFinder: (t) => ({ matchEntireCell: () => ({ findNext() {
          const i = rows.findIndex((r) => r[0] === t);
          return i < 0 ? null : { getRow: () => i + 1 };
        } }) }) };
      }
      return {
        getValues: () => rows.slice(a - 1, a - 1 + (c || 1)).map((r) => r.slice(b - 1, b - 1 + (d || 1))),
        setValue(v) { rows[a - 1][b - 1] = v; },
        setValues(v) { v.forEach((r, i) => r.forEach((x, j) => { rows[a - 1 + i][b - 1 + j] = x; })); },
      };
    },
  };
  w.tabs = tabs;
  const ss = { getSheetByName: (n) => tabs[n] || null, insertSheet: (n) => (tabs[n] = new Sheet()) };
  const lock = () => ({ tryLock: () => true, waitLock() {}, releaseLock() {} });
  let now = 1.8e12;
  class FakeDate extends Date {
    constructor(...a) { if (a.length) super(...a); else super(now); }
    static now() { return now; }
  }
  w.weekly = JSON.parse(fs.readFileSync(weeklyPath, 'utf8'));
  w.latest = JSON.parse(fs.readFileSync(latestPath, 'utf8'));
  const reply = (c, body) => ({ getResponseCode: () => c, getContentText: () => body || '' });
  const ctx = {
    Date: FakeDate,
    PropertiesService: { getScriptProperties: () => ({
      getProperty: (k) => (k in props ? props[k] : null),
      getProperties: () => Object.assign({}, props),
      setProperty(k, v) { props[k] = String(v); },
      setProperties(m) { Object.assign(props, m); },
      deleteProperty(k) { delete props[k]; },
    }) },
    SpreadsheetApp: { openById: () => ss, flush() {} },
    LockService: { getScriptLock: lock, getUserLock: () => ({ tryLock: () => !o.busy, releaseLock() {} }) },
    Session: { getActiveUser: () => ({ getEmail: () => o.active }), getEffectiveUser: () => ({ getEmail: () => OWNER }) },
    Logger: { log(m) { w.logs.push(m); } },
    Utilities: {
      Charset: { UTF_8: 1 }, DigestAlgorithm: { SHA_256: 1 },
      computeHmacSha256Signature: (m, k) => Array.from(new Int8Array(crypto.createHmac('sha256', k).update(m).digest())),
      computeDigest: (a, m) => Array.from(new Int8Array(crypto.createHash('sha256').update(m).digest())),
      base64Encode: (m) => Buffer.from(m).toString('base64'),
      base64EncodeWebSafe: (m) => Buffer.from(m).toString('base64url'),
      getUuid: () => 'a-b', sleep(ms) { w.slept += ms; now += ms; }, formatDate: () => '20270104',
    },
    Gmail: { Users: { Messages: { send() { w.gmail++; } } } },
    UrlFetchApp: { fetch(url, q) {
      if (url.includes('weekly.json')) return reply(o.site || 200, JSON.stringify(w.weekly));
      if (url.includes('latest.json')) return reply(200, JSON.stringify(w.latest));
      const p = JSON.parse(q.payload);
      w.tries++;
      now += o.slow;
      const c = o.codes[p.to[0]] || 200;
      if (c === 200) { w.mails.push(p); w.keys.push(q.headers['Idempotency-Key'] || ''); }
      if (o.onMail) o.onMail(w, p);
      return reply(c);
    } },
  };
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(code, 'utf8'), ctx);
  w.o = o;
  w.ctx = ctx;
  w.id = (e) => ctx.tokenFor_(e, 's3cret');
  tabs.unsubscribes = new Sheet();
  tabs.unsubscribes.appendRow(['id', 'at', 'via']);
  tabs.subscribers = new Sheet();
  tabs.subscribers.appendRow(['id', 'email', 'name', 'status', 'a', 'b', 'form', 'c', '']);
  w.add = (e, name) => tabs.subscribers.appendRow([w.id(e), e, name || '', 'active', '', '', 'form', '', '']);
  for (let i = 1; i <= o.readers; i++) w.add(`r${i}@example.com`, i === 1 ? '<홍길동>' : '');
  w.to = () => w.mails.map((m) => m.to[0].split('@')[0]);
  return w;
}
const pick = (w) => ({ to: w.to(), logs: w.logs.slice(), tries: w.tries, sends: w.tabs.sends ? w.tabs.sends.rows.length - 1 : 0 });
const out = {};
let w;

w = world(); w.ctx.sendIssue(); out.untested = pick(w);

w = world(); w.ctx.sendTest();
out.test = Object.assign(pick(w), { subject: w.mails[0].subject });
w.mails.length = 0; w.logs.length = 0; w.ctx.sendIssue();
const m = w.mails[0];
out.full = Object.assign(pick(w), { subject: m.subject, from: m.from, headers: m.headers, keys: w.keys.slice(1),
  greeted: m.html.includes('&lt;홍길동&gt;님') && m.text.includes('<홍길동>님'), slots: /__MODAK/.test(m.html + m.text),
  link: m.html.includes('unsubscribe/?t=' + w.id('r1@example.com')), rows: w.tabs.sends.rows.slice(),
  welcomeRow: m.html.includes('data-section="welcome"') });
w.mails.length = 0; w.logs.length = 0; w.ctx.sendIssue(); out.again = pick(w);
w.weekly.issue_id = '2099-W01'; w.logs.length = 0; w.ctx.sendIssue(); out.nextUntested = pick(w);
w.ctx.sendTest(); w.mails.length = 0; w.ctx.sendIssue(); out.nextIssue = pick(w);
w.ctx.record_(w.id('r1@example.com'), 'button');
out.forgotten = [w.tabs.sends, w.tabs.subscribers, w.tabs.unsubscribes].map((s) => s.rows.filter((r) => r[0] === w.id('r1@example.com')).length);

w = world(); w.ctx.sendTest(); w.mails.length = 0; w.weekly.html += ' '; w.ctx.sendIssue(); out.changed = pick(w);

for (const active of ['', 'visitor@example.com']) {
  w = world({ active }); w.props.TESTED_MAIL = w.ctx.mailMark_(w.weekly);
  w.ctx.sendTest(); w.ctx.sendIssue(); out['visitor' + active] = pick(w);
}

w = world({ codes: { 'r2@example.com': 429 } }); w.ctx.sendTest(); w.mails.length = 0; w.logs.length = 0; w.ctx.sendIssue();
out.quota = pick(w); w.o.codes = {}; w.mails.length = 0; w.logs.length = 0; w.ctx.sendIssue(); out.resumed = pick(w);

w = world({ codes: { 'r2@example.com': 422 } }); w.ctx.sendTest(); w.mails.length = 0; w.logs.length = 0; w.ctx.sendIssue(); out.badAddress = pick(w);

const bad = {}; for (let i = 1; i <= 9; i++) bad[`r${i}@example.com`] = 422;
w = world({ readers: 9, codes: bad }); w.ctx.sendTest(); w.logs.length = 0; w.tries = 0; w.ctx.sendIssue(); out.allRefused = pick(w);

w = world({ readers: 5, slow: 100000 }); w.ctx.sendTest(); w.mails.length = 0; w.logs.length = 0; w.ctx.sendIssue(); out.time = pick(w);

// r3 leaves while r1's mail goes out; r2 unsubscribed long ago but a stale row is left.
w = world({ onMail(x, p) { if (p.to[0].startsWith('r1')) x.ctx.record_(x.id('r3@example.com'), 'button'); } });
w.ctx.sendTest(); w.mails.length = 0; w.logs.length = 0;
w.tabs.unsubscribes.appendRow([w.id('r2@example.com'), '', 'button']); w.ctx.sendIssue(); out.left = pick(w);

// A new reader gets the welcome with this issue, then the owner sends the same issue.
w = world({ readers: 1 }); w.ctx.sendTest(); w.mails.length = 0; w.logs.length = 0;
w.add('new@example.com'); w.props['q_' + w.id('new@example.com')] = '0';
w.ctx.sendIssue(); w.ctx.processWelcomeQueue(); w.ctx.sendIssue();
out.welcome = Object.assign(pick(w), { subjects: w.mails.map((x) => x.subject), via: w.tabs.sends.rows.slice(1).map((r) => r[3]) });

w = world({ busy: true }); w.ctx.sendTest(); w.mails.length = 0; w.ctx.sendIssue(); out.busy = pick(w);
w = world({ site: 404 }); w.ctx.sendTest(); w.ctx.sendIssue(); out.site = pick(w);
w = world({ resend: false }); w.ctx.sendTest(); w.ctx.sendIssue(); out.gmail = Object.assign(pick(w), { gmail: w.gmail });
console.log(JSON.stringify(out));
