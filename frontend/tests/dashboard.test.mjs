import test from 'node:test'
import assert from 'node:assert/strict'
import { buildDashboard, pickExpiringLots, summarizeWorkoutCard, WORKOUT_DAY_STATE } from '../src/models/dashboard.js'

const lot = (id, expirationStatus, expiryDate, status = 'ACTIVE') => ({ id, ingredientName: `재료${id}`, expirationStatus, expiryDate, status })

test('보관 중인 재고 중 기한 경과·오늘·임박만 급한 순서와 날짜순으로 고른다', () => {
  const inventory = { groups: [
    { lots: [lot(1, 'IMMINENT', '2026-11-15'), lot(2, 'NORMAL', '2026-12-01'), lot(3, 'EXPIRED', '2026-11-10')] },
    { lots: [lot(4, 'TODAY', '2026-11-13'), lot(5, 'IMMINENT', '2026-11-14'), lot(6, 'EXPIRED', '2026-11-01', 'DISPOSED')] },
  ] }
  assert.deepEqual(pickExpiringLots(inventory).map((l) => l.id), [3, 4, 5, 1])
})

test('기한 미등록·정상 재고만 있으면 빈 목록이다', () => {
  assert.deepEqual(pickExpiringLots({ groups: [{ lots: [lot(1, 'UNKNOWN', null), lot(2, 'NORMAL', '2026-12-01')] }] }), [])
})

test('대시보드 응답은 구매 완료가 아닌 장보기 항목만 부족분으로 담는다', () => {
  const result = buildDashboard({
    date: '2026-11-13',
    meals: [{ id: 1 }],
    inventory: { groups: [{ lots: [lot(1, 'TODAY', '2026-11-13')] }] },
    shoppingItems: [{ id: 1, status: 'NEEDED' }, { id: 2, status: 'PARTIAL' }, { id: 3, status: 'PURCHASED' }],
  })
  assert.equal(result.date, '2026-11-13')
  assert.deepEqual(result.meals, [{ id: 1 }])
  assert.deepEqual(result.expiringLots.map((l) => l.id), [1])
  assert.deepEqual(result.shortages.map((s) => s.id), [1, 2])
})


test('오늘의 운동 요약은 루틴 없음·휴식일·세션(기록 전후·차단)을 구분한다', () => {
  const noRoutine = summarizeWorkoutCard({ state: WORKOUT_DAY_STATE.NO_ROUTINE })
  assert.equal(noRoutine.state, WORKOUT_DAY_STATE.NO_ROUTINE)
  assert.equal(noRoutine.badge, '루틴 없음')
  assert.equal(noRoutine.ctaLabel, '루틴 만들기')

  const rest = summarizeWorkoutCard({
    state: WORKOUT_DAY_STATE.REST_DAY,
    weeklyPlannedSessions: 3,
    weeklyCompletedCount: 1,
    weeklyTotalActualMinutes: 30,
  })
  assert.equal(rest.state, WORKOUT_DAY_STATE.REST_DAY)
  assert.equal(rest.badge, '휴식일')
  assert.equal(rest.weeklyLabel, '이번 주 완료 1/3회 · 총 30분')

  const sessionPending = summarizeWorkoutCard({
    state: WORKOUT_DAY_STATE.SESSION,
    focusArea: '하체',
    title: '하체 30분',
    plannedMinutes: 30,
    totalExerciseCount: 6,
    mainExerciseNames: ['스쿼트', '런지'],
    logStatus: null,
    weeklyPlannedSessions: 3,
    weeklyCompletedCount: 0,
    weeklyTotalActualMinutes: 0,
  })
  assert.equal(sessionPending.badge, '오늘 운동')
  assert.equal(sessionPending.description, '하체 · 30분 · 6종목')
  assert.equal(sessionPending.ctaLabel, '운동 시작하기')

  const sessionDone = summarizeWorkoutCard({
    state: WORKOUT_DAY_STATE.SESSION,
    focusArea: '하체',
    title: '하체 30분',
    plannedMinutes: 30,
    totalExerciseCount: 6,
    logStatus: 'COMPLETED',
    actualMinutes: 25,
    weeklyPlannedSessions: 3,
    weeklyCompletedCount: 1,
    weeklyTotalActualMinutes: 25,
  })
  assert.equal(sessionDone.badge, '기록 · 완료')
  assert.equal(sessionDone.logLabel, '완료 · 25분')
  assert.equal(sessionDone.ctaLabel, '운동 기록 보기')

  const blocked = summarizeWorkoutCard({
    state: WORKOUT_DAY_STATE.SESSION,
    title: '하체 30분',
    startBlocked: true,
    adjustNote: '가슴 통증으로 운동 시작을 제한했어요.',
  })
  assert.equal(blocked.badge, '시작 제한')
  assert.equal(blocked.startBlocked, true)
})
