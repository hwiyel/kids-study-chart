'use strict';
/* 별 적립·보존·히스토리 계산 테스트 (화면 없이 로직만) */
const test = require('node:test');
const assert = require('node:assert/strict');
const { loadLogic } = require('./helpers');

const { C, R } = loadLogic();
const KID = 'k1';
const TODAY = '2026-03-18'; // 수요일
const day = (n) => C.addDays(TODAY, n);
const repeat = (id, more) => ({ id, child_id: KID, name: id, type: 'repeat', required: true, weekdays: [], active: true, ...more });
const progress = (id, more) => repeat(id, { type: 'progress', unit: '쪽', ...more });
const done = (item, date, more) => ({ id: item + date, child_id: KID, item_id: item, date, status: 'done', progress_to: null, ...more });
const praise = (date, delta = 1) => ({ id: 'bp' + date, child_id: KID, date, delta });

/* ---------- 적립 ---------- */

test('필수를 모두 끝낸 날만 +10점이고, 하나라도 빠지면 0점', () => {
  const items = [repeat('a'), repeat('b')];
  assert.equal(R.earnedFor([done('a', TODAY)], items, KID, []), 0);
  assert.equal(R.earnedFor([done('a', TODAY), done('b', TODAY)], items, KID, []), 10);
  assert.equal(R.earnedFor([done('a', TODAY), done('b', TODAY), done('a', day(-1)), done('b', day(-1))], items, KID, []), 20);
  assert.equal(R.earnedFor([done('a', TODAY), done('b', TODAY, { status: 'not_done' })], items, KID, []), 0);
});

test('선택 항목은 별을 주지도 막지도 않는다', () => {
  const items = [repeat('a'), repeat('opt', { required: false })];
  assert.equal(R.earnedFor([done('a', TODAY)], items, KID, []), 10);
  assert.equal(R.earnedFor([done('a', TODAY), done('opt', TODAY)], items, KID, []), 10);
  assert.equal(R.earnedFor([done('opt', TODAY)], items, KID, []), 0);
  assert.equal(R.earnedFor([done('opt', TODAY)], [items[1]], KID, []), 0);
});

test('요일을 고른 필수 항목은 그 요일에만 센다', () => {
  const items = [repeat('a'), repeat('mon', { weekdays: [1] }), progress('tue', { weekdays: [2] })];
  assert.equal(R.isDayRequiredDone([done('a', TODAY)], items, KID, TODAY), true); // 수
  assert.equal(R.isDayRequiredDone([done('a', day(-2))], items, KID, day(-2)), false); // 월
  assert.equal(R.isDayRequiredDone([done('a', day(-1))], items, KID, day(-1)), false); // 화
  assert.equal(R.isDayRequiredDone([done('a', day(-1)), done('tue', day(-1))], items, KID, day(-1)), true);
});

test('진도형은 숫자를 적어도 완료이고, 목표만 정한 날은 완료가 아니다', () => {
  const items = [progress('p')];
  assert.equal(R.earnedFor([done('p', TODAY, { status: 'planned', progress_to: 12 })], items, KID, []), 10);
  assert.equal(R.earnedFor([done('p', TODAY, { status: 'planned', daily_target_to: 12 })], items, KID, []), 0);
});

test('다른 아이의 기록과 별은 섞이지 않는다', () => {
  const items = [repeat('a'), repeat('z', { child_id: 'k2' })];
  const records = [done('a', TODAY), { ...done('z', TODAY), child_id: 'k2' }, { ...done('z', day(-1)), child_id: 'k2' }];
  const bonus = [{ ...praise(TODAY), child_id: 'k2' }];
  assert.equal(R.earnedFor(records, items, KID, bonus), 10);
  assert.equal(R.earnedFor(records, items, 'k2', bonus), 21);
  assert.equal(R.familyEarned(records, items, bonus), 31);
});

test('칭찬 별은 누적 별과 오늘 별에 더해진다', () => {
  const items = [repeat('a')];
  const bonus = [praise(day(-1)), praise(TODAY), praise(TODAY)];
  assert.equal(R.earnedFor([done('a', TODAY)], items, KID, bonus), 13);
  assert.equal(R.todayEarned([done('a', TODAY)], items, KID, TODAY, bonus), 12);
  assert.equal(R.todayEarned([], items, KID, TODAY, bonus), 2);
});

test('쓴 별은 승인된 요청만 빠지고, 레벨은 누적 별로 정해진다', () => {
  const reqs = [['approved', 30], ['pending', 20], ['rejected', 50]].map(([status, cost]) => ({ child_id: KID, status, cost }));
  assert.equal(R.spentFor(reqs, KID), 30);
  assert.equal(R.balanceOf(100, R.spentFor(reqs, KID)), 70);
  assert.equal(R.spendableOf(100, 30, R.pendingCostFor(reqs, KID)), 50);
  assert.deepEqual([0, 59, 60, 149, 150, 1849, 1850, 9999].map((n) => R.levelInfo(n).n), [1, 1, 2, 2, 3, 8, 9, 9]);
});

/* ---------- 연속 달성·쉬는 날 ---------- */

test('연속 달성은 빈 날에 끊기고, 쉬는 날은 건너뛰며, 아직 안 끝난 오늘은 끊지 않는다', () => {
  const items = [repeat('a')];
  const on = (...ns) => ns.map((n) => done('a', day(n)));
  assert.equal(R.streak(on(-1, -2, -3), KID, TODAY, items, {}), 3);
  assert.equal(R.streak(on(0, -1, -2, -3), KID, TODAY, items, {}), 4);
  assert.equal(R.streak(on(-1, -4, -5), KID, TODAY, items, {}), 1);
  const off = { [day(-2)]: '', [day(-3)]: '여행' };
  assert.equal(R.streak(on(-1, -4, -5), KID, TODAY, items, off), 3);
  assert.equal(R.streak(on(-1, -2, -4, -5), KID, TODAY, items, off), 4); // 쉬는 날에 해낸 날은 +1일
  assert.equal(R.earnedFor(on(-2), items, KID, []), 10);
});

/* ---------- 히스토리 ---------- */

test('히스토리는 별이 쌓인 날만 최근부터, 필수·칭찬을 나눠 누적과 함께 보여 준다', () => {
  const items = [repeat('a'), repeat('b')];
  const records = [done('a', day(-3)), done('b', day(-3)), done('a', day(-2)), done('a', TODAY), done('b', TODAY)];
  const bonus = [praise(day(-1)), praise(TODAY), praise(TODAY)];
  assert.deepEqual(R.starHistory(records, items, KID, bonus), [
    { date: TODAY, daily: 10, bonus: 2, stars: 12, total: 23 },
    { date: day(-1), daily: 0, bonus: 1, stars: 1, total: 11 },
    { date: day(-3), daily: 10, bonus: 0, stars: 10, total: 10 }
  ]);
  assert.equal(R.earnedFor(records, items, KID, bonus), 23);
  assert.deepEqual(R.starHistory([], items, KID, []), []);
});

/* ---------- 지난 별 보존 ---------- */

/* 앱과 같은 방식으로 별을 센다: 지금 항목·기록 + 삭제한 항목의 흔적 */
function past(db, today) {
  const items = db.items.concat(db.removed);
  const records = db.records.concat(R.removedRecords(db.removed));
  const history = R.starHistory(records, items, KID, db.bonus).filter((r) => r.date < today);
  const total = history.length ? history[0].total : 0;
  return { history, total, level: R.levelInfo(total).n, streak: R.streak(records, KID, C.addDays(today, -1), items, {}) };
}
function change(item, patch, today) {
  const before = R.ruleOf(item);
  Object.assign(item, patch);
  R.logRuleChange(item, before, today);
}
function remove(db, id, today) {
  const item = db.items.find((i) => i.id === id);
  const trace = R.removedItemOf(item, db.records, today);
  if (trace) db.removed.push(trace);
  db.items = db.items.filter((i) => i !== item);
  db.records = db.records.filter((r) => r.item_id !== id);
  return trace;
}
/* 39일 연속 필수(매일 a·p, 토요일 sat)를 해낸 집. opt(선택)와 idle(꺼 둔 필수)은 한 번도 안 했다 */
function family() {
  const items = [repeat('a'), progress('p'), repeat('opt', { required: false }), repeat('sat', { weekdays: [6] }), repeat('idle', { active: false })];
  const db = { items, records: [], removed: [], bonus: [praise(day(-5))] };
  for (let n = 1; n <= 39; n++) {
    db.records.push(done('a', day(-n)), done('p', day(-n), { progress_to: 100 - n }));
    if (C.dow(day(-n)) === 6) db.records.push(done('sat', day(-n)));
  }
  return db;
}

const set = (db, ids, patch) => ids.forEach((id) => change(db.items.find((i) => i.id === id), patch, TODAY));
const REQUIRED = ['a', 'p', 'sat'];
const EDITS = {
  '필수 항목 추가': (db) => db.items.push(repeat('new', { start_date: TODAY })),
  '선택을 필수로': (db) => set(db, ['opt'], { required: true }),
  '필수를 모두 선택으로': (db) => set(db, REQUIRED, { required: false }),
  '요일 늘리기': (db) => set(db, ['sat'], { weekdays: [3, 6] }),
  '필수를 모두 끄기': (db) => set(db, REQUIRED, { active: false }),
  '꺼 둔 필수 켜기': (db) => set(db, ['idle'], { active: true }),
  '하루에 두 번 변경': (db) => { set(db, ['opt'], { required: true }); set(db, ['opt'], { weekdays: [3] }); },
  '항목 하나 삭제': (db) => remove(db, 'p', TODAY),
  '항목 전부 삭제': (db) => ['a', 'p', 'opt', 'sat', 'idle'].forEach((id) => remove(db, id, TODAY))
};
for (const [name, edit] of Object.entries(EDITS)) {
  test('지난 별·레벨·연속 달성·히스토리가 그대로다: ' + name, () => {
    const db = family();
    const before = past(db, TODAY);
    assert.deepEqual([before.total, before.level, before.streak], [391, 4, 39]);
    edit(db);
    assert.deepEqual(past(db, TODAY), before);
    assert.deepEqual(past(JSON.parse(JSON.stringify(db)), TODAY), before, '저장했다가 다시 읽은 뒤');
  });
}

test('바뀐 규칙은 그날부터 적용된다', () => {
  const db = { items: [repeat('a'), repeat('opt', { required: false })], records: [done('a', day(-1)), done('a', TODAY)] };
  change(db.items[1], { required: true }, TODAY);
  assert.equal(R.isDayRequiredDone(db.records, db.items, KID, day(-1)), true);
  assert.equal(R.isDayRequiredDone(db.records, db.items, KID, TODAY), false);
  change(db.items[1], { required: false }, day(3));
  assert.equal(R.isDayRequiredDone(db.records, db.items, KID, TODAY), false); // 필수였던 날로 남는다
  assert.equal(R.isDayRequiredDone([done('a', day(3))], db.items, KID, day(3)), true);
});

test('삭제한 항목은 그날부터 세지 않고, 흔적에는 이름·숫자·메모가 없다', () => {
  const db = family();
  const trace = remove(db, 'p', TODAY);
  assert.deepEqual(Object.keys(trace).sort(), ['active', 'child_id', 'done_dates', 'id', 'removed_on', 'required', 'type', 'weekdays']);
  assert.equal(trace.done_dates.length, 39);
  assert.equal(R.isDayRequiredDone([done('a', TODAY)], db.items.concat(db.removed), KID, TODAY), true);
  assert.equal(remove(db, 'opt', TODAY), null, '별과 상관없던 선택 항목은 흔적이 필요 없다');
});

test('추가한 날이 저장돼 있지 않은 예전 항목도 id의 시각으로 지난 별을 지킨다', () => {
  const idAt = (iso) => 'it_' + Date.parse(iso).toString(36) + 'ab1z';
  assert.equal(R.startDateOf({ id: idAt('2026-03-14T00:00:00+09:00') }), '2026-03-14');
  assert.equal(R.startDateOf({ id: idAt('2026-03-14T23:59:59+09:00') }), '2026-03-14');
  ['it_first_read', 'it_second_homework', 'it_zzzzzzzzabcd', 'x', ''].forEach((id) => assert.equal(R.startDateOf({ id }), '', id));

  const late = repeat(idAt('2026-03-14T09:00:00+09:00'));
  const records = [-6, -5, -4, -3, -2].map((n) => done('it_first_read', day(n))).concat(done(late.id, day(-2)));
  // 추가 전 이틀 + 둘 다 해낸 하루. 추가한 뒤 안 한 이틀은 별이 없다
  assert.equal(R.earnedFor(records, [repeat('it_first_read'), late], KID, []), 30);
});

test('두 달 동안 항목을 아무렇게나 바꿔도 지난날은 변하지 않는다', () => {
  let seed = 20260318;
  const rnd = (n) => { seed = (seed * 1103515245 + 12345) % 2147483648; return Math.floor(seed / 2147483648 * n); };
  const weekdays = () => [[], [1, 2, 3, 4, 5], [1, 3], [0, 6]][rnd(4)];
  let edits = 0;
  for (let round = 0; round < 20; round++) {
    let nextId = 0;
    const make = (more) => (rnd(2) ? repeat : progress)('i' + nextId++, { required: rnd(4) > 0, weekdays: weekdays(), ...more });
    let db = { items: [make(), make(), make()], records: [], removed: [], bonus: [] };
    for (let n = -60; n <= 0; n++) {
      const date = day(n);
      for (let k = rnd(3); k > 0; k--) {
        const before = past(db, date);
        const item = db.items[rnd(db.items.length)];
        const kind = ['add', 'required', 'weekdays', 'active', 'remove'][rnd(5)];
        if (kind === 'add') db.items.push(make({ start_date: date }));
        else if (kind === 'required') change(item, { required: !R.isRequiredItem(item) }, date);
        else if (kind === 'weekdays') change(item, { weekdays: weekdays() }, date);
        else if (kind === 'active') change(item, { active: !item.active }, date);
        else if (db.items.length > 1) remove(db, item.id, date);
        db = JSON.parse(JSON.stringify(db));
        assert.deepEqual(past(db, date), before, `${round}번째, ${date}, ${kind}`);
        edits++;
      }
      db.items.forEach((item) => { if (rnd(8)) db.records.push(done(item.id, date)); });
    }
    const items = db.items.concat(db.removed);
    const records = db.records.concat(R.removedRecords(db.removed));
    const history = R.starHistory(records, items, KID, []);
    assert.equal(history.length ? history[0].total : 0, R.earnedFor(records, items, KID, []));
  }
  assert.ok(edits > 1000);
});
