import test from 'node:test'
import assert from 'node:assert/strict'
import { FOCUS_ADJUST_OPTIONS, needsNewRoutine, sessionFocusLabel, sessionMinuteOptions } from '../src/models/workout.js'

test('활성 루틴이 없으면 새 루틴을 만들어야 한다', () => {
  assert.equal(needsNewRoutine(undefined, '2026-12-08'), true)
  assert.equal(needsNewRoutine({ routineId: null, plannedUntil: null }, '2026-12-08'), true)
})

test('루틴 기간이 오늘보다 앞서 끝났으면 새 루틴을 만들어야 한다', () => {
  assert.equal(needsNewRoutine({ routineId: 1, plannedUntil: '2026-12-07' }, '2026-12-08'), true)
})

test('루틴 기간 안이면 기존 루틴을 보여 준다', () => {
  assert.equal(needsNewRoutine({ routineId: 1, plannedUntil: '2026-12-08' }, '2026-12-08'), false)
  assert.equal(needsNewRoutine({ routineId: 1, plannedUntil: '2026-12-20' }, '2026-12-08'), false)
})

test('기간 정보가 없으면 기존 루틴을 그대로 보여 준다', () => {
  assert.equal(needsNewRoutine({ routineId: 1 }, '2026-12-08'), false)
})

test('시간 칩은 현재 시간과 상관없이 15·30·45·60분을 모두 보여 준다', () => {
  assert.deepEqual(sessionMinuteOptions(15), [15, 30, 45, 60])
  assert.deepEqual(sessionMinuteOptions(60), [15, 30, 45, 60])
  assert.deepEqual(sessionMinuteOptions(null), [15, 30, 45, 60])
})

test('허용 값이 아닌 예전 세션 시간은 칩에 함께 넣는다', () => {
  assert.deepEqual(sessionMinuteOptions(14), [14, 15, 30, 45, 60])
})

test('세션 부위 코드를 한글로 보여 준다', () => {
  assert.equal(sessionFocusLabel('LOWER'), '하체')
  assert.equal(sessionFocusLabel('UPPER'), '상체')
  assert.equal(sessionFocusLabel('CORE_CARDIO'), '유산소·코어')
  assert.equal(sessionFocusLabel('RECOVERY'), '회복')
  assert.equal(sessionFocusLabel('UNKNOWN_X'), 'UNKNOWN_X')
  assert.equal(sessionFocusLabel(null), '')
})

test('부위 조정 칩은 백엔드 부위 코드로 선택 여부를 판단한다', () => {
  assert.deepEqual(FOCUS_ADJUST_OPTIONS.map(o => o.focus), ['UPPER', 'LOWER', 'RECOVERY'])
  assert.ok(FOCUS_ADJUST_OPTIONS.every(o => o.prompt.startsWith(o.label)))
})
