'use strict';
/* 진짜 화면(jsdom)과 진짜 server.py를 이어서, 누른 것이 별·히스토리·서버에 맞게 남는지 본다 */
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const assert = require('node:assert/strict');
const { startServer, openApp, until, loadLogic } = require('./helpers');

const { C } = loadLogic();
const NOW = '2026-03-18T10:00:00+09:00'; // 수요일
const TOMORROW = '2026-03-19T10:00:00+09:00';
const TODAY = '2026-03-18';
const childId = 'k1';

/* 39일 연속 필수(매일 a·p, 토요일 sat)를 해냈고 칭찬 별 1개, 쓴 별 120개인 집.
   opt(선택)와 idle(꺼 둔 필수)은 한 번도 안 했다 — 지난 규칙이 안 남으면 opt·idle을 필수로 켜는 순간 지난 별이 사라진다 */
function family() {
  const item = (id, more) => ({ id, child_id: childId, name: '항목 ' + id, type: 'repeat', required: true, weekdays: [], active: true, ...more });
  const state = {
    sc_seeded: '1',
    sc_children: [{ id: childId, name: '첫째', color: '#3B6FD8', sort_order: 0 }],
    sc_items: [item('a', { sort_order: 0 }), item('opt', { required: false, sort_order: 1 }), item('p', { type: 'progress', unit: '쪽', sort_order: 2 }),
      item('sat', { weekdays: [6], sort_order: 3 }), item('idle', { active: false, sort_order: 4 })],
    sc_settings: { week_start_day: 1, reward_shop_enabled: true, family_goal_enabled: true },
    sc_bonus_points: [{ id: 'b1', child_id: childId, date: '2026-03-10', delta: 1, created_at: '2026-03-10T00:00:00.000Z' }],
    sc_reward_reqs: [{ id: 'q1', child_id: childId, reward_id: 'x', reward_name: '간식', cost: 120, status: 'approved', created_at: '2026-03-10T00:00:00.000Z' }]
  };
  for (let n = 1; n <= 39; n++) {
    const date = C.addDays(TODAY, -n);
    state['sc_rec_' + date] = (C.dow(date) === 6 ? ['a', 'p', 'sat'] : ['a', 'p']).map((id) => ({ id: id + n, child_id: childId, item_id: id, date, status: 'done', progress_to: id === 'p' ? 100 - n : null }));
  }
  return state;
}

/* 테스트가 중간에 실패해도 화면을 닫아 실행이 멈춰 있지 않게 한다 */
async function openForTest(t, opts) {
  const app = await openApp(opts);
  t.after(() => { app.close(); assert.deepEqual(app.errors, [], '화면 오류'); });
  return app;
}

async function withFamily(t) {
  const server = await startServer();
  t.after(() => server.stop());
  await server.put(family());
  return {
    server,
    open: (now = NOW) => openForTest(t, { server, childId, now })
  };
}

test('아이가 필수를 다 체크하면 별이 쌓이고, 다른 기기에서도 똑같이 보인다', async (t) => {
  const { open } = await withFamily(t);
  const app = await open();
  const before = app.stars();
  assert.deepEqual([before.total, before.level, before.streak, before.today], [391, 'Lv 4', '🔥 39일 연속', '⭐ 오늘 +0']);
  assert.equal(before.history.length, 39);

  app.check('a');
  assert.equal(app.stars().total, 391, '하나만 하면 아직 별이 없다');
  app.check('p');
  const after = app.stars();
  assert.deepEqual([after.total, after.streak, after.today], [401, '🔥 40일 연속', '⭐ 오늘 +10']);
  assert.deepEqual(after.history, [TODAY + ' | 필수 할 일 완료 +10 | +10누적 401', ...before.history]);

  await app.saved();
  const other = await open();
  assert.deepEqual(other.stars(), after);

  app.check('a'); // 한 번 더 누르면 풀린다
  assert.deepEqual(app.stars(), before);
  await app.saved();
  assert.deepEqual((await open()).stars(), before);
});

test('부모가 준 칭찬 별이 히스토리에 쌓이고 되돌릴 수 있다', async (t) => {
  const { open } = await withFamily(t);
  const app = await open();
  const before = app.stars();
  await app.toParent('today');
  app.click(app.id('praise-add-k1'));
  app.click(app.id('praise-add-k1'));
  app.click(app.id('praise-undo-k1'));
  await app.saved();
  app.toChild();
  const after = app.stars();
  assert.equal(after.total, before.total + 1);
  assert.equal(after.history[0], TODAY + ' | 칭찬 별 +1 | +1누적 392');
  assert.deepEqual((await open()).stars(), after);
});

const toggle = (app, id) => app.click(`[data-role="toggle-active"][data-item-id="${id}"]`);
const PARENT_EDITS = {
  '필수 항목 추가': (app) => {
    app.click(app.id('add-item-k1'));
    app.$('[aria-label="항목 이름"]').value = '새 항목';
    app.click(app.id('item-save'));
  },
  '선택을 필수로': (app) => app.editItem('opt', () => app.click('[data-required="true"]')),
  '필수를 모두 선택으로': (app) => ['a', 'p', 'sat'].forEach((id) => app.editItem(id, () => app.click('[data-required="false"]'))),
  '토요일 항목에 수요일 추가': (app) => app.editItem('sat', () => app.click('[data-weekday="3"]')),
  '필수를 모두 끄기': (app) => ['a', 'p', 'sat'].forEach((id) => toggle(app, id)),
  '꺼 둔 필수 켜기': (app) => toggle(app, 'idle'),
  '하나 삭제': (app) => app.deleteItem('p'),
  '전부 삭제': (app) => ['a', 'opt', 'p', 'sat', 'idle'].forEach((id) => app.deleteItem(id))
};
for (const [name, edit] of Object.entries(PARENT_EDITS)) {
  test('부모가 항목을 바꿔도 지난 별은 그대로다: ' + name, async (t) => {
    const { open } = await withFamily(t);
    const app = await open();
    const before = app.stars();
    await app.toParent('manage');
    edit(app);
    await app.saved();
    app.toChild();
    assert.deepEqual(app.stars(), before);
    assert.deepEqual((await open()).stars(), before, '새로 연 기기');
    assert.deepEqual((await open(TOMORROW)).stars().history, before.history, '다음 날');
  });
}

for (const key of ['sc_removed_items', 'sc_items']) {
  test(`삭제하다 ${key} 저장에 실패하면 기록과 별을 지우지 않는다`, async (t) => {
    const { server, open } = await withFamily(t);
    const app = await open();
    const before = app.stars();
    await app.toParent('manage');
    const proto = app.window.Storage.prototype;
    const setItem = proto.setItem;
    proto.setItem = function (k, v) { if (k === key) throw new Error('QuotaExceededError'); return setItem.call(this, k, v); };
    ['a', 'p', 'sat'].forEach((id) => app.deleteItem(id));
    proto.setItem = setItem;
    app.toChild();
    assert.deepEqual(app.stars(), before);
    await app.saved();
    assert.equal((await server.state()).sc_items.length, 5);
    assert.deepEqual((await open()).stars(), before);
  });
}

test('서버가 잠시 끊겨도 체크한 것이 나중에 저장된다', async (t) => {
  const { server, open } = await withFamily(t);
  const app = await open();
  app.net.down = true;
  app.check('a');
  app.check('p');
  await until(() => app.net.failedPuts > 0, '저장 시도');
  assert.equal((await server.state())['sc_rec_' + TODAY], undefined);
  app.net.down = false;
  await app.saved();
  assert.equal((await open()).stars().total, 401);
});

test('서버 없이 써도 다시 열면 별이 남아 있다', async (t) => {
  const local = {};
  for (const [k, v] of Object.entries(family())) local[k] = typeof v === 'string' ? v : JSON.stringify(v);
  const app = await openForTest(t, { local, childId, now: NOW });
  app.check('a');
  app.check('p');
  const after = app.stars();
  assert.equal(after.total, 401);
  const again = await openForTest(t, { local: app.localState(), childId, now: NOW });
  assert.deepEqual(again.stars(), after);
});

test('처음 켠 서버에는 예시 데이터가 채워진다', async (t) => {
  const server = await startServer();
  t.after(() => server.stop());
  const app = await openForTest(t, { server, childId: 'c_first', now: NOW });
  await app.saved();
  const state = await server.state();
  assert.deepEqual(state.sc_children.map((c) => c.id), ['c_first', 'c_second']);
  assert.equal(state.sc_items.length, 6);
  assert.ok(!('parent_pin' in state.sc_settings));
});

const NEW_THEMES = [
  { key: 'snake', emoji: '🐍', label: '뱀', level4: '똬리 장인', level9: '전설의 뱀' },
  { key: 'chem', emoji: '🧪', label: '화학', level4: '색깔 변신술사', level9: '화학의 전설' }
];
for (const T of NEW_THEMES) {
  test(`아이가 ${T.label} 테마를 고르면 화면과 칭호가 바뀌고, 다른 기기에서도 그대로다`, async (t) => {
    const { open } = await withFamily(t);
    const app = await open();
    const before = app.stars();
    app.click(app.id('open-theme'));
    app.click(app.id('theme-pick-' + T.key));
    assert.equal(app.text('#toast'), `${T.emoji} ${T.label} 세계로 바뀌었어요!`);

    const check = (a) => {
      assert.ok(a.$('.child-view.t-' + T.key));
      assert.equal(a.text('.hello-emoji'), T.emoji);
      assert.equal(a.text(a.id('kid-level')), T.level4);
      assert.deepEqual(a.stars(), before, '별은 그대로');
    };
    check(app);
    await app.saved();
    check(await open());
  });

  test(`${T.label} 테마의 마지막 레벨까지 칭호가 있다`, async (t) => {
    const server = await startServer();
    t.after(() => server.stop());
    const state = family();
    state.sc_themes = { [childId]: T.key };
    state.sc_bonus_points[0].delta = 100000;
    await server.put(state);
    const app = await openForTest(t, { server, childId, now: NOW });
    assert.equal(app.text(app.id('kid-level-n')), 'Lv 9');
    assert.equal(app.text(app.id('kid-level')), T.level9);
  });
}

/* 테스트 화면은 기본으로 움직임 줄이기 상태라 색종이가 없다 — 켠 다음, 색종이 캔버스에 쓰인 글자를 모은다 */
async function confettiTexts(t, themeKey) {
  const { open } = await withFamily(t);
  const app = await open();
  const texts = new Set();
  const ctx = new Proxy({ fillText: (s) => texts.add(s) }, { get: (o, k) => o[k] || (() => {}), set: () => true });
  app.window.matchMedia = () => ({ matches: false, addEventListener() {}, addListener() {} });
  app.window.HTMLCanvasElement.prototype.getContext = () => ctx;
  app.click(app.id('open-theme'));
  app.click(app.id('theme-pick-' + themeKey));
  app.check('a');
  await until(() => texts.size > 0, '색종이');
  return [...texts];
}

test('화학 테마의 색종이에는 원자 번호가 붙은 원소기호가 섞이고, 다른 테마에는 없다', async (t) => {
  const chem = await confettiTexts(t, 'chem');
  const elements = chem.filter((s) => /^[A-Za-z]+$|^\d+$/.test(s)).sort();
  assert.deepEqual(elements, ['1', '10', '11', '2', '6', '79', '8', 'Au', 'C', 'H', 'He', 'Na', 'Ne', 'O']);
  assert.deepEqual((await confettiTexts(t, 'snake')).filter((s) => /[A-Za-z0-9]/.test(s)), []);
});

test('화학 배경의 원소 카드는 번호, 기호, 이름이 맞다', () => {
  const css = fs.readFileSync(path.join(__dirname, '..', 'public', 'index.html'), 'utf8').match(/\.t-chem\{[\s\S]*?\n  \}/)[0];
  const cards = [...css.matchAll(/%3Ctext[^%]*%3E([^%]+)%3C\/text%3E/g)].map((m) => m[1]);
  const got = [];
  for (let i = 0; i < cards.length; i += 3) got.push(cards.slice(i, i + 3).join(' '));
  assert.deepEqual(got, ['1 H 수소', '8 O 산소', '6 C 탄소', '11 Na 나트륨', '79 Au 금']);
});

test('관리 탭에서 테마를 바꾸면 이름에 맞는 조사(로/으로)로 알린다', async (t) => {
  const { open } = await withFamily(t);
  const app = await open();
  await app.toParent('manage');
  const said = {};
  for (const key of ['dino', 'soccer', 'fantasy', 'racing', 'cat', 'snake', 'chem', 'space']) {
    app.click(app.id('theme-opt-k1-' + key));
    said[key] = app.text('#toast');
  }
  assert.deepEqual(said, {
    dino: '첫째의 세계를 🦕 공룡으로 바꿨어요',
    soccer: '첫째의 세계를 ⚽ 축구로 바꿨어요',
    fantasy: '첫째의 세계를 🦄 판타지로 바꿨어요',
    racing: '첫째의 세계를 🏎️ 레이싱으로 바꿨어요',
    cat: '첫째의 세계를 고양이로 바꿨어요',
    snake: '첫째의 세계를 🐍 뱀으로 바꿨어요',
    chem: '첫째의 세계를 🧪 화학으로 바꿨어요',
    space: '첫째의 세계를 🚀 우주로 바꿨어요'
  });
});

test('테마를 고른 적 없는 아이의 기본 테마는 새 테마가 생겨도 그대로다', async (t) => {
  const server = await startServer();
  t.after(() => server.stop());
  const state = family();
  state.sc_children = Array.from({ length: 8 }, (_, i) => ({ id: 'k' + (i + 1), name: '아이 ' + (i + 1), color: '#3B6FD8', sort_order: i }));
  await server.put(state);
  const app = await openForTest(t, { server, childId, now: NOW });
  await app.toParent('manage');
  const now = [...app.window.document.querySelectorAll('[data-role="theme-now"]')].map((e) => e.textContent);
  assert.deepEqual(now, ['🚀 우주', '🦕 공룡', '⚽ 축구', '🦄 판타지', '🏎️ 레이싱', '🐱 고양이', '🚀 우주', '🦕 공룡']);
});

const tintedEmojis = (app, sel) => [...app.window.document.querySelectorAll(sel + ' .theme-emoji-cat')].map((e) => e.textContent);

test('아이가 고양이 테마를 고르면 화면과 칭호가 바뀌고, 다른 기기에서도 그대로다', async (t) => {
  const { open } = await withFamily(t);
  const app = await open();
  const before = app.stars();
  app.click(app.id('open-theme'));
  const picks = [...app.window.document.querySelectorAll('[data-role="pick-theme"]')].map((e) => e.dataset.testid.replace('theme-pick-', ''));
  assert.deepEqual(picks, ['space', 'dino', 'soccer', 'fantasy', 'racing', 'cat', 'snake', 'chem']);
  assert.deepEqual(tintedEmojis(app, '.theme-grid'), ['🐱'], '하늘색은 고양이에만');
  app.click(app.id('theme-pick-cat'));
  assert.equal(app.text('#toast'), '고양이 세계로 바뀌었어요!', '알림에 노란 고양이가 없다');

  const check = (a) => {
    assert.ok(a.$('.child-view.t-cat'));
    assert.deepEqual(tintedEmojis(a, '.child-view'), ['🐱', '🐱', '🐱'], '인사말·아이 버튼·진행 바');
    assert.equal(a.text(a.id('kid-level')), '낮잠 장인');
    assert.deepEqual(a.stars(), before, '별은 그대로');
  };
  check(app);
  await app.saved();
  check(await open());
});

test('고양이 테마의 마지막 레벨까지 칭호가 있다', async (t) => {
  const server = await startServer();
  t.after(() => server.stop());
  const state = family();
  state.sc_themes = { [childId]: 'cat' };
  state.sc_bonus_points[0].delta = 100000;
  await server.put(state);
  const app = await openForTest(t, { server, childId, now: NOW });
  assert.equal(app.text(app.id('kid-level-n')), 'Lv 9');
  assert.equal(app.text(app.id('kid-level')), '전설의 고양이');
});

test('부모가 관리 탭에서 고양이 테마로 바꿔도 알림에 노란 고양이가 없다', async (t) => {
  const { open } = await withFamily(t);
  const app = await open();
  await app.toParent('manage');
  app.click(app.id('theme-opt-k1-cat'));
  assert.equal(app.text('#toast'), '첫째의 세계를 고양이로 바꿨어요');
  assert.equal(app.text('[data-role="theme-now"]'), '🐱 고양이');
  app.click(app.id('theme-opt-k1-dino'));
  assert.match(app.text('#toast'), /🦕 공룡/, '다른 테마의 알림은 그대로');
});

test('관리 탭에서 JSON 백업을 가져오면 서버까지 복원되고 옛 기록은 사라진다', async (t) => {
  const { server, open } = await withFamily(t);
  const app = await open();
  await app.toParent('manage');
  await app.importBackup({
    app: 'study-check', version: 1,
    children: [{ id: 'k9', name: '막내', color: '#1B7F4B', sort_order: 0 }],
    items: [{ id: 'a9', child_id: 'k9', name: '그림책', type: 'repeat', required: true, weekdays: [], active: true, sort_order: 0 }],
    removed_items: [],
    daily_records: [{ id: 'r9', child_id: 'k9', item_id: 'a9', date: '2026-03-17', status: 'done', progress_to: null }],
    settings: { week_start_day: 0, parent_pin: '9999', reward_shop_enabled: true, family_goal_enabled: false },
    day_offs: { '2026-03-01': '여행' },
    reward_shop: { themes: { k9: 'cat' }, rewards: [], reward_requests: [], family_goal: null, bonus_points: [] }
  });
  await until(async () => (await server.state()).sc_children?.[0]?.id === 'k9', '서버에 복원');
  const state = await server.state();
  assert.deepEqual(Object.keys(state).filter((k) => k.startsWith('sc_rec_')), ['sc_rec_2026-03-17'], '옛 날짜 기록은 서버에서도 지워진다');
  assert.deepEqual(state.sc_day_offs, { '2026-03-01': '여행' });
  assert.deepEqual(state.sc_themes, { k9: 'cat' });
  assert.ok(!('parent_pin' in state.sc_settings), '백업 속 PIN은 저장되지 않는다');
  const verify = await fetch(server.url + 'api/pin/verify', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ pin: '0000' }) });
  assert.equal((await verify.json()).valid, true, '지금 PIN이 그대로다');
});

test('두 기기가 같은 날 동시에 체크해도 둘 다 남는다', async (t) => {
  const { server, open } = await withFamily(t);
  const a = await open();
  const b = await open();
  b.check('a');
  await b.saved();
  /* a는 b의 변경을 아직 못 받은 상태에서 같은 날짜 키를 바꾼다 — 충돌 후 병합돼야 한다 */
  a.check('p');
  await until(async () => {
    const recs = (await server.state())['sc_rec_' + TODAY] || [];
    return recs.some((r) => r.item_id === 'a') && recs.some((r) => r.item_id === 'p');
  }, '두 기기 기록이 모두 서버에 남음');
  await a.saved();
  assert.equal(a.stars().total, 401, '병합된 화면에서도 별이 쌓인다');
  assert.deepEqual((await open()).stars().total, 401);
});

/* fn이 돌려주는 약속이 풀릴 때까지 멈춰 세우는 문 */
function gate() {
  let open;
  const wait = new Promise((r) => { open = r; });
  return { wait, open };
}
const todayRecs = async (server) => (await server.state())['sc_rec_' + TODAY] || [];
const doneIds = async (server) => (await todayRecs(server)).filter((r) => r.status === 'done').map((r) => r.item_id).sort();

test('한 기기가 되돌린 칭찬 별은 다른 기기와 겹쳐 저장돼도 되살아나지 않는다', async (t) => {
  const { server, open } = await withFamily(t);
  const a = await open();
  await a.toParent('today');
  a.click(a.id('praise-add-k1'));
  await a.saved();
  const mine = (await server.state()).sc_bonus_points[1].id;
  const b = await open();
  await b.toParent('today');
  b.click(b.id('praise-add-k1'));
  await b.saved();
  a.click(a.id('praise-undo-k1')); // a는 b의 별을 아직 모른다
  await a.saved();
  const ids = (await server.state()).sc_bonus_points.map((x) => x.id);
  assert.equal(ids.length, 2);
  assert.ok(ids.includes('b1') && !ids.includes(mine), '되돌린 별은 없고 b가 준 별은 남는다');
});

test('그날 기록이 지워졌다 다시 생겨도 다른 기기의 체크를 덮지 않는다', async (t) => {
  const { server, open } = await withFamily(t);
  const key = 'sc_rec_' + TODAY;
  const rec = (id) => ({ id: 'r' + id, child_id: childId, item_id: id, date: TODAY, status: 'done', progress_to: null });
  await server.put({ [key]: [rec('a')] });
  const a = await open();
  await server.put({ [key]: null });
  await server.put({ [key]: [rec('opt')] });
  a.check('p');
  await until(async () => (await doneIds(server)).includes('p'), 'p 저장');
  assert.deepEqual(await doneIds(server), ['opt', 'p']);
});

test('충돌을 합치는 사이에 새로고침이 끼어들어도 체크가 사라지지 않는다', async (t) => {
  const { server, open } = await withFamily(t);
  const a = await open();
  const b = await open();
  b.check('a');
  await b.saved();
  const g = gate();
  let conflicted = false, held = false;
  a.net.after = (method, status) => { if (status === 409) conflicted = true; };
  a.net.before = (method) => { if (method === 'GET' && conflicted && !held) { held = true; return g.wait; } };
  a.check('p');
  await until(() => held, '충돌 뒤 최신 상태 요청');
  a.window.dispatchEvent(new a.window.Event('focus')); // 15초 주기 새로고침과 같은 경로
  await new Promise((r) => setTimeout(r, 200));
  g.open();
  await until(async () => (await doneIds(server)).length === 2, '두 체크 모두 저장', 4000);
  await a.saved();
});

const BACKUP = {
  app: 'study-check', version: 1,
  children: [{ id: 'k9', name: '막내', color: '#1B7F4B', sort_order: 0 }],
  items: [{ id: 'a9', child_id: 'k9', name: '그림책', type: 'repeat', required: true, weekdays: [], active: true, sort_order: 0 }],
  daily_records: [{ id: 'r9', child_id: 'k9', item_id: 'a9', date: '2026-03-17', status: 'done', progress_to: null }]
};

test('앞선 저장이 끝나기 전에 복원하고 다른 기기가 끼어들어도 옛 기록이 섞이지 않는다', async (t) => {
  const { server, open } = await withFamily(t);
  const a = await open();
  await a.toParent('manage');
  a.toChild();
  const g = gate();
  let held = false;
  a.net.after = (method) => { if (method === 'PUT' && !held) { held = true; return g.wait; } };
  a.check('a');
  await until(() => held, '첫 저장');
  const b = await open();
  await a.toParent('manage');
  await a.importBackup(BACKUP);
  b.check('p');
  await until(async () => (await doneIds(server)).length === 2, 'b 저장');
  g.open();
  await until(async () => (await server.state()).sc_children[0].id === 'k9', '서버에 복원');
  await a.saved();
  assert.deepEqual(Object.keys(await server.state()).filter((k) => k.startsWith('sc_rec_')), ['sc_rec_2026-03-17']);
});

for (const key of ['sc_rec_2026-03-17', 'sc_bonus_points']) {
  test(`복원하다 ${key} 저장에 실패하면 원래 데이터로 돌아간다`, async (t) => {
    const { server, open } = await withFamily(t);
    const app = await open();
    const before = app.stars();
    const saved = await server.state();
    await app.toParent('manage');
    const proto = app.window.Storage.prototype;
    const setItem = proto.setItem;
    let failed = false;
    proto.setItem = function (k, v) { if (k === key && !failed) { failed = true; throw new Error('QuotaExceededError'); } return setItem.call(this, k, v); };
    await app.importBackup(BACKUP);
    proto.setItem = setItem;
    assert.ok(failed);
    await until(() => /복원하지 못했어요/.test(app.text('#toast')), '실패 안내');
    await new Promise((r) => setTimeout(r, 400));
    assert.deepEqual(await server.state(), saved, '서버 데이터가 그대로다');
    app.toChild();
    assert.deepEqual(app.stars(), before);
  });
}

test('앱이 내보낸 백업을 새 서버에 가져오면 별과 히스토리가 똑같다', async (t) => {
  const { open } = await withFamily(t);
  const app = await open();
  const before = app.stars();
  await app.toParent('manage');
  let blob;
  app.window.URL.createObjectURL = (x) => { blob = x; return 'blob:x'; };
  app.window.URL.revokeObjectURL = () => {};
  app.click(app.id('export-json'));
  const backup = JSON.parse(await new Promise((r) => { const f = new app.window.FileReader(); f.onload = () => r(f.result); f.readAsText(blob); }));

  const fresh = await startServer();
  t.after(() => fresh.stop());
  const other = await openForTest(t, { server: fresh, childId: 'c_first', now: NOW });
  await other.saved();
  await other.toParent('manage');
  await other.importBackup(backup);
  await other.saved();
  assert.deepEqual((await openForTest(t, { server: fresh, childId, now: NOW })).stars(), before);
  const state = await fresh.state();
  assert.ok(!('sc_rewards' in state), '보상을 고친 적이 없는 집은 복원 뒤에도 기본 보상이 보인다(빈 상점이 되지 않는다)');
  assert.ok(!('sc_family_goal' in state));
});
