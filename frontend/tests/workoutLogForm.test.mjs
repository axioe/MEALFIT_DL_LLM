import test from 'node:test'
import assert from 'node:assert/strict'
import { initialWorkoutLogForm, routineDayKey } from '../src/models/workout.js'

test('주간 요약(saved)이 늦게 도착하거나 저장 상태가 바뀌면 RoutineDay key가 바뀐다', () => {
  const day = { sessionId: 42, date: '2026-12-08', durationMinutes: 30 }
  const beforeSummary = routineDayKey(day, undefined)
  const afterPartial = routineDayKey(day, { sessionId: 42, status: 'PARTIAL', actualMinutes: 15 })
  const afterSkipped = routineDayKey(day, { sessionId: 42, status: 'SKIPPED', actualMinutes: 0 })
  const afterMinutesEdit = routineDayKey(day, { sessionId: 42, status: 'PARTIAL', actualMinutes: 20 })

  assert.notEqual(beforeSummary, afterPartial)
  assert.notEqual(afterPartial, afterSkipped)
  assert.notEqual(afterPartial, afterMinutesEdit)
})

test('운동 기록 폼 초기값은 저장된 상태와 시간을 우선한다', () => {
  const day = { sessionId: 42, date: '2026-12-08', durationMinutes: 30, startBlocked: false }

  assert.deepEqual(
    initialWorkoutLogForm(day, undefined),
    { status: 'COMPLETED', minutes: '30' },
  )
  assert.deepEqual(
    initialWorkoutLogForm(day, { status: 'PARTIAL', actualMinutes: 15 }),
    { status: 'PARTIAL', minutes: '15' },
  )
  assert.deepEqual(
    initialWorkoutLogForm(day, { status: 'SKIPPED', actualMinutes: 0 }),
    { status: 'SKIPPED', minutes: '30' },
  )
})

test('위험 신호로 차단된 세션은 항상 SKIPPED로 초기화된다', () => {
  const blockedDay = { sessionId: 42, date: '2026-12-08', durationMinutes: 30, startBlocked: true }

  assert.deepEqual(
    initialWorkoutLogForm(blockedDay, undefined),
    { status: 'SKIPPED', minutes: '30' },
  )
  assert.deepEqual(
    initialWorkoutLogForm(blockedDay, { status: 'COMPLETED', actualMinutes: 30 }),
    { status: 'SKIPPED', minutes: '30' },
  )
})
