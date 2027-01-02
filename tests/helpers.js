'use strict';
/* 테스트 도우미 — index.html을 고치지 않고 그 안의 스크립트를 그대로 꺼내 실행한다. */
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { isDeepStrictEqual } = require('node:util');
const { spawn } = require('node:child_process');

const ROOT = path.join(__dirname, '..');
const HTML = fs.readFileSync(path.join(ROOT, 'public', 'index.html'), 'utf8');

/* 화면 없이 계산 로직만 불러온다(document가 없으면 UI 부분은 스스로 실행을 멈춘다). */
function loadLogic() {
  const code = [...HTML.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]).join('\n;\n');
  return new Function('window', 'document', code + '\n;return { C: StudyCheckCore, R: StudyCheckRewards };')();
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(check, what, ms = 10000) {
  const end = Date.now() + ms;
  for (;;) {
    const v = await check();
    if (v) return v;
    if (Date.now() > end) throw new Error('시간 안에 되지 않음: ' + what);
    await sleep(20);
  }
}

/* 임시 DB로 진짜 server.py를 띄운다(127.0.0.1의 빈 포트). */
async function startServer() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'study-chart-test-'));
  const code = [
    'import server',
    'from werkzeug.serving import make_server',
    's = make_server("127.0.0.1", 0, server.app, threaded=True)',
    'print(s.server_port, flush=True)',
    's.serve_forever()'
  ].join('\n');
  const proc = spawn(process.env.PYTHON || 'python3', ['-c', code], {
    cwd: ROOT, env: { ...process.env, DB_PATH: path.join(dir, 'test.db'), PYTHONDONTWRITEBYTECODE: '1' }
  });
  let out = '', err = '', exited = false;
  proc.stdout.on('data', (d) => { out += d; });
  proc.stderr.on('data', (d) => { err += d; });
  proc.on('error', (e) => { err += e.message; exited = true; });
  proc.on('exit', () => { exited = true; });
  await until(() => {
    if (exited) throw new Error('서버를 띄우지 못함(pip install -r requirements-dev.txt 를 했는지 확인):\n' + err);
    return /^\d+\n/.test(out);
  }, '서버 시작');
  const url = 'http://127.0.0.1:' + Number(out) + '/';
  return {
    url,
    state: async () => (await (await fetch(url + 'api/state')).json()).state,
    async put(body) {
      const r = await fetch(url + 'api/state', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      if (!r.ok) throw new Error('PUT ' + r.status);
    },
    async stop() {
      if (!exited) { proc.kill(); await until(() => exited, '서버 종료'); }
      fs.rmSync(dir, { recursive: true, force: true });
    }
  };
}

/* 앱 화면을 새 기기에서 연 것처럼 띄운다. 시계는 now에 멈춰 있어 테스트를 언제 돌려도 결과가 같다.
   server가 없으면 서버 없이 브라우저 저장만 쓰는 모드. local은 이미 저장돼 있던 localStorage 값. */
async function openApp({ server = null, local = {}, childId, now }) {
  const { JSDOM, VirtualConsole } = require('jsdom');
  const errors = [];
  const vc = new VirtualConsole();
  vc.on('jsdomError', (e) => { if (!/Not implemented/.test(e.message)) errors.push(e.detail || e); });
  /* before/after: 요청을 보내기 직전·응답을 화면에 돌려주기 직전에 잠깐 붙잡아 기기끼리 겹치는 순간을 만든다 */
  const net = { down: false, failedPuts: 0, before: null, after: null };
  const nowMs = Date.parse(now);
  const url = server ? server.url : 'http://localhost/';
  const html = server ? await (await fetch(url)).text() : HTML;
  const dom = new JSDOM(html, {
    url, runScripts: 'dangerously', pretendToBeVisual: true, virtualConsole: vc,
    beforeParse(w) {
      const RealDate = w.Date;
      w.Date = class extends RealDate {
        constructor(...a) { if (a.length) super(...a); else super(nowMs); }
        static now() { return nowMs; }
      };
      w.fetch = async (u, o) => {
        if (!server || net.down) {
          if (o && o.method === 'PUT') net.failedPuts++;
          throw new TypeError('offline');
        }
        const method = (o && o.method) || 'GET';
        if (net.before) await net.before(method);
        const res = await fetch(new URL(u, url), o);
        if (net.after) await net.after(method, res.status);
        return res;
      };
      w.matchMedia = () => ({ matches: true, addEventListener() {}, addListener() {} });
      w.HTMLCanvasElement.prototype.getContext = () => null;
      w.scrollTo = () => {};
      Object.keys(local).forEach((k) => w.localStorage.setItem(k, local[k]));
      w.sessionStorage.setItem('sc_child_id', childId);
    }
  });
  const w = dom.window;
  const $ = (sel) => w.document.querySelector(sel);
  const el = (sel) => { const e = $(sel); if (!e) throw new Error('화면에 없음: ' + sel); return e; };
  const id = (t) => `[data-testid="${t}"]`;
  const click = (sel) => el(sel).click();
  const text = (sel) => el(sel).textContent;
  await until(() => $(id('kid-dash')), '아이 화면 열기').catch((e) => { w.close(); throw e; });

  const app = {
    window: w, $, id, click, text, errors, net,
    localState() {
      const out = {};
      for (let i = 0; i < w.localStorage.length; i++) { const k = w.localStorage.key(i); out[k] = w.localStorage.getItem(k); }
      return out;
    },
    /* 이 기기의 기록이 서버에 그대로 저장될 때까지 기다린다 */
    async saved() {
      /* 앱처럼 문자열이 아닌 값은 JSON으로 풀어 비교한다('1'과 1은 같은 값) */
      const plain = (v) => { try { return JSON.parse(v); } catch { return v; } };
      const only = (o) => Object.fromEntries(Object.entries(o).filter(([k]) => k.startsWith('sc_')).map(([k, v]) => [k, plain(v)]));
      await until(async () => isDeepStrictEqual(only(app.localState()), only(await server.state())), '서버 저장');
    },
    /* 관리 탭에서 백업 파일을 고르고 확인까지 누른다 */
    async importBackup(backup) {
      const input = el(id('import-file'));
      const file = new w.File([JSON.stringify(backup)], 'backup.json', { type: 'application/json' });
      Object.defineProperty(input, 'files', { value: [file], configurable: true });
      input.dispatchEvent(new w.Event('change'));
      await until(() => $(id('confirm-ok')), '복원 확인 창');
      click(id('confirm-ok'));
    },
    async toParent(tab) {
      click(id('to-parent'));
      for (let i = 0; i < 4; i++) click('[data-pin-key="0"]');
      await until(() => $(id('go-child')), '부모 화면 열기');
      click(`[data-tab="${tab}"]`);
    },
    toChild() { click(id('go-child')); },
    check(itemId) { click(`.kid-list [data-item-id="${itemId}"]`); },
    editItem(itemId, change) {
      click(`[data-role="edit-item"][data-item-id="${itemId}"]`);
      change();
      click(id('item-save'));
    },
    deleteItem(itemId) {
      click(`[data-role="edit-item"][data-item-id="${itemId}"]`);
      click(id('item-delete'));
      click(id('confirm-ok'));
    },
    /* 아이 화면에 보이는 별 관련 값 전부. 히스토리는 레벨 카드를 눌러 연 화면에서 읽는다 */
    stars() {
      const out = { level: text(id('kid-level-n')), streak: text(id('kid-streak')), today: text(id('kid-today-stars')) };
      click(id('kid-level-card'));
      out.total = Number(text(id('star-history-total')).replace(/\D/g, ''));
      while ($(id('star-history-more'))) click(id('star-history-more'));
      out.history = [...w.document.querySelectorAll('.star-hist-row')].map((r) => [
        r.dataset.date, r.querySelector('.shop-cost').textContent, r.querySelector('.star-hist-n').textContent
      ].join(' | '));
      click(id('star-history') + ' [aria-label="닫기"]');
      return out;
    },
    close() { w.close(); }
  };
  return app;
}

module.exports = { loadLogic, startServer, openApp, until };
