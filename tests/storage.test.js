'use strict';
/* 브라우저 저장소에 쓰고 다시 읽는 부분과 내보내기 테스트 */
const test = require('node:test');
const assert = require('node:assert/strict');
const { loadLogic } = require('./helpers');

const { C } = loadLogic();

function memoryStorage(entries = {}) {
  const map = new Map(Object.entries(entries));
  return {
    map,
    full: false,
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem(k, v) { if (this.full) throw new Error('QuotaExceededError'); map.set(k, String(v)); },
    removeItem: (k) => { map.delete(k); },
    key: (i) => [...map.keys()][i] ?? null,
    get length() { return map.size; }
  };
}
const RECORD = { id: 'r1', child_id: 'k1', item_id: 'i1', date: '2026-03-17', status: 'done', progress_to: 3 };

test('저장한 값을 그대로 다시 읽는다', () => {
  const storage = memoryStorage();
  const store = C.createStore(storage);
  const data = {
    children: [{ id: 'k1', name: '첫째' }],
    items: [{ id: 'i1', child_id: 'k1', start_date: '2026-03-01', rule_log: [{ until: '2026-03-10', required: false, weekdays: [], active: true }] }],
    removed: [{ id: 'i0', child_id: 'k1', removed_on: '2026-03-10', done_dates: ['2026-03-09'] }],
    bonus: [{ id: 'b1', child_id: 'k1', date: '2026-03-17', delta: 1 }],
    dayOffs: { '2026-03-01': '' },
    reqs: [{ id: 'q1', child_id: 'k1', cost: 5, status: 'approved' }]
  };
  store.saveChildren(data.children);
  store.saveItems(data.items);
  store.saveRemovedItems(data.removed);
  store.saveBonus(data.bonus);
  store.saveDayOffs(data.dayOffs);
  store.saveReqs(data.reqs);
  store.saveRecordsForDate('2026-03-17', [RECORD]);
  store.saveRecordsForDate('2026-03-16', [{ ...RECORD, id: 'r0', date: '2026-03-16' }]);

  const loaded = C.createStore(storage).loadAll();
  for (const key of Object.keys(data)) assert.deepEqual(loaded[key], data[key], key);
  assert.deepEqual(loaded.records.map((r) => r.id).sort(), ['r0', 'r1']);

  store.saveRecordsForDate('2026-03-16', []);
  assert.equal(storage.getItem('sc_rec_2026-03-16'), null);
  assert.deepEqual(store.loadAll().records, [RECORD]);
});

test('깨진 날짜 하나가 있어도 나머지 기록은 읽는다', () => {
  const store = C.createStore(memoryStorage({ 'sc_rec_2026-03-16': '{깨짐', 'sc_rec_2026-03-17': JSON.stringify([RECORD]), sc_removed_items: 'null' }));
  const loaded = store.loadAll();
  assert.deepEqual(loaded.records, [RECORD]);
  assert.deepEqual(loaded.removed, []);
});

test('처음 한 번만 예시를 채우고, 있던 데이터는 덮어쓰지 않는다', () => {
  const storage = memoryStorage();
  const store = C.createStore(storage);
  assert.equal(store.seedIfNeeded(), true);
  store.saveChildren([{ id: 'k1', name: '첫째' }]);
  assert.equal(store.seedIfNeeded(), false);
  assert.deepEqual(store.loadAll().children, [{ id: 'k1', name: '첫째' }]);
});

test('저장 공간이 없으면 실패를 알리고 있던 값은 남는다', () => {
  const storage = memoryStorage();
  const store = C.createStore(storage);
  assert.equal(store.saveItems([{ id: 'i1' }]), true);
  storage.full = true;
  assert.equal(store.saveItems([]), false);
  assert.equal(store.saveRemovedItems([]), false);
  assert.deepEqual(store.loadAll().items, [{ id: 'i1' }]);

  const empty = memoryStorage();
  empty.full = true;
  assert.equal(C.createStore(empty).seedIfNeeded(), false);
  assert.equal(empty.getItem('sc_seeded'), null);
});

test('JSON 내보내기에 별 계산에 필요한 값이 모두 있고 PIN은 없다', () => {
  const out = C.buildExportJSON({
    children: [{ id: 'k1' }], items: [{ id: 'i1' }], removed: [{ id: 'i0' }], records: [RECORD],
    settings: { week_start_day: 1, parent_pin: '4821' }, dayOffs: { '2026-03-01': '' }, bonus: [{ id: 'b1' }], reqs: [{ id: 'q1' }]
  }, '2026-03-18T00:00:00.000Z');
  assert.deepEqual(out.daily_records, [RECORD]);
  assert.deepEqual(out.removed_items, [{ id: 'i0' }]);
  assert.deepEqual(out.day_offs, { '2026-03-01': '' });
  assert.deepEqual(out.reward_shop.bonus_points, [{ id: 'b1' }]);
  assert.deepEqual(out.reward_shop.reward_requests, [{ id: 'q1' }]);
  assert.deepEqual(out.settings, { week_start_day: 1 });
  assert.ok(!JSON.stringify(out).includes('4821'));
});

test('CSV 내보내기는 수식으로 읽힐 글자를 막고 숫자는 그대로 둔다', () => {
  const csv = C.buildCSV({ children: [], items: [], records: [{ ...RECORD, progress_to: -5, memo: '=1+1', item_name_snapshot: '국어, "읽기"' }] });
  const row = csv.split('\r\n')[1];
  assert.ok(row.includes(",'=1+1,"));
  assert.ok(row.includes(',-5,'));
  assert.ok(row.includes('"국어, ""읽기"""'));
});

test('JSON 백업을 가져오면 기록·쉬는 날·보상 상점이 복원되고 PIN은 가져오지 않는다', () => {
  const backup = C.buildExportJSON({
    children: [{ id: 'k1', name: '첫째' }], items: [{ id: 'i1', child_id: 'k1', name: '책읽기' }],
    removed: [{ id: 'i0', child_id: 'k1' }], records: [RECORD],
    settings: { week_start_day: 0, parent_pin: '4821', reward_shop_enabled: true },
    dayOffs: { '2026-03-01': '여행' }, themes: { k1: 'cat' },
    rewards: [{ id: 'rw1' }], reqs: [{ id: 'q1' }], family: { title: '목표' }, bonus: [{ id: 'b1' }]
  }, '2026-03-18T00:00:00.000Z');
  const res = C.parseImportJSON(JSON.parse(JSON.stringify(backup)));
  assert.equal(res.ok, true, res.error);
  assert.deepEqual(res.data.records, [RECORD], 'daily_records가 기록으로 들어온다');
  assert.deepEqual(res.data.dayOffs, { '2026-03-01': '여행' });
  assert.deepEqual(res.data.themes, { k1: 'cat' });
  assert.deepEqual(res.data.rewards, [{ id: 'rw1' }]);
  assert.deepEqual(res.data.reqs, [{ id: 'q1' }]);
  assert.deepEqual(res.data.family, { title: '목표' });
  assert.deepEqual(res.data.bonus, [{ id: 'b1' }]);
  assert.deepEqual(res.data.removed, [{ id: 'i0', child_id: 'k1' }]);
  assert.equal(res.data.settings.week_start_day, 0);
  assert.ok(!('parent_pin' in res.data.settings), 'PIN은 가져오지 않는다');
});

test('형식이 어긋난 백업은 거부하고, 같은 기록이 겹치면 마지막 것만 남는다', () => {
  const base = { app: 'study-check', version: 1, children: [{ id: 'k1', name: '첫째' }], items: [{ id: 'i1', child_id: 'k1', name: '책읽기' }] };
  assert.equal(C.parseImportJSON(null).ok, false);
  assert.equal(C.parseImportJSON({ ...base, app: 'other' }).ok, false);
  assert.equal(C.parseImportJSON({ ...base, children: [{ id: 'k1' }] }).ok, false, '이름 없는 아이');
  assert.equal(C.parseImportJSON({ ...base, children: [{ id: 'k1', name: 'a' }, { id: 'k1', name: 'b' }] }).ok, false, 'id 중복');
  const orphan = C.parseImportJSON({ ...base, items: [...base.items, { id: 'i2', child_id: '없음', name: 'x' }] });
  assert.deepEqual(orphan.data.items.map((x) => x.id), ['i1'], '아이가 없는 항목은 화면에 나오지 않으니 빼고 가져온다');
  assert.equal(C.parseImportJSON({ ...base, daily_records: [{ ...RECORD, date: '2026-02-30' }] }).ok, false, '없는 날짜');
  const dup = C.parseImportJSON({ ...base, daily_records: [RECORD, { ...RECORD, id: 'r2', progress_to: 9 }] });
  assert.equal(dup.ok, true, dup.error);
  assert.deepEqual(dup.data.records.map((r) => r.id), ['r2']);
});
