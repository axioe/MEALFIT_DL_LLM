// 운동 안전·조정 블랙박스 테스트 (MEALFIT-129, PRD QA-27·31·33, D18 안전 기준)
// 케이스 ID(BB-WO-nn)는 결과서에 운동 항목이 들어가기 전 임시 번호다. 결과서 번호가 정해지면 맞춘다.
// 세션은 요일 고정 배치(주 6일 = 월~토)라, 오늘 세션이 필요한 케이스는 일요일에 건너뛴다.
import { test, expect } from '@playwright/test'
import { call, day, expectSafeError, users } from '../helpers.js'
import { EQUIPMENT_CODES, INTENSITY_ABOVE_LOW_CODES, KNEE_LOAD_CODES, NON_DUMBBELL_CODES, codesOf, sessionDays } from '../workout-codes.js'

const ROUTINE = '/api/v1/workout-routines'
const LOG = '/api/v1/workout-logs'
const isSundayInSeoul = () => new Date(`${day(0)}T00:00:00Z`).getUTCDay() === 0

async function makeRoutine(request, user, data) {
  const r = await call(request, 'POST', `${ROUTINE}/recommend`, { user, data: { startDate: day(0), ...data } })
  expect(r.status, r.text).toBe(201)
  return r.body
}

async function week(request, user, anyDay) {
  const r = await call(request, 'GET', `${ROUTINE}/current`, { user, params: { week: anyDay } })
  expect(r.status, r.text).toBe(200)
  return r.body
}

const adjust = (request, user, routineId, date, prompt) =>
  call(request, 'PATCH', `${ROUTINE}/${routineId}/sessions/${date}`, { user, data: { prompt } })

const record = (request, user, data) => call(request, 'POST', LOG, { user, data })

/** 주 6일 루틴을 만들고 오늘 세션을 돌려준다 */
async function todaySession(request, user, extra = {}) {
  const routine = await makeRoutine(request, user, {
    goal: 'hypertrophy', daysPerWeek: 6, sessionMinutes: 30, equipment: ['dumbbell'], injuries: [], ...extra,
  })
  const today = routine.days.find((d) => d.date === day(0))
  expect(today?.sessionId, '주 6일 루틴은 월~토 오늘 세션이 있다').toBeTruthy()
  return { routine, today }
}

test.describe('운동 루틴 생성 조건', () => {
  test('BB-WO-01 운동 조건이 없으면 루틴을 만들지 않고 빠진 항목을 안내한다', async ({ request }) => {
    const r = await call(request, 'POST', `${ROUTINE}/recommend`, { user: users().wonew, data: {} })
    expect(r.status).toBe(422)
    expect(r.body.code).toBe('WORKOUT_001')
    expect(r.body.message).toContain('운동 목표')
    expectSafeError(r)
  })

  test('BB-WO-02 허용 범위 밖 조건(회당 20분·없는 목표)은 400으로 거부한다', async ({ request }) => {
    const user = users().wonew
    for (const data of [
      { goal: 'hypertrophy', daysPerWeek: 3, sessionMinutes: 20 },
      { goal: 'flying', daysPerWeek: 3, sessionMinutes: 30 },
    ]) {
      const r = await call(request, 'POST', `${ROUTINE}/recommend`, { user, data })
      expect(r.status, JSON.stringify(data)).toBe(400)
      expect(r.body.code).toBe('WORKOUT_002')
      expectSafeError(r)
    }
  })

  test('BB-WO-03 로그인하지 않으면 루틴·기록 API를 쓸 수 없다', async ({ request }) => {
    for (const [method, path] of [['GET', `${ROUTINE}/current`], ['POST', `${ROUTINE}/recommend`], ['GET', `${LOG}/summary`]]) {
      const r = await call(request, method, path, { data: method === 'POST' ? {} : undefined })
      expect(r.status, `${method} ${path}`).toBe(401)
    }
  })
})

test.describe('QA-27 루틴 생성과 그날만 조정', () => {
  test('BB-WO-04 주 3일·30분·덤벨 → 30분 이내, 맨몸·덤벨 운동만, 다음 주는 정확히 3회', async ({ request }) => {
    const user = users().wo
    const routine = await makeRoutine(request, user, {
      goal: 'hypertrophy', daysPerWeek: 3, sessionMinutes: 30, equipment: ['dumbbell'], injuries: [],
    })
    const next = sessionDays(await week(request, user, day(7)))
    expect(next).toHaveLength(3)
    const all = [...sessionDays(routine), ...next]
    expect(all.length).toBeGreaterThan(3)
    for (const d of all) {
      expect(d.date >= day(0), `${d.date}는 오늘 이후`).toBe(true)
      expect(d.durationMinutes).toBeGreaterThan(0)
      expect(d.durationMinutes).toBeLessThanOrEqual(30)
      for (const code of codesOf(d)) expect(NON_DUMBBELL_CODES, `${d.date} ${code}`).not.toContain(code)
    }
    expect(routine.disclaimer).toContain('의학적 진단')
  })

  test('BB-WO-05 "오늘은 15분만 가능해" → 그 세션만 15분 이내, 다른 날은 그대로', async ({ request }) => {
    const user = users().wo
    const routine = await makeRoutine(request, user, {
      goal: 'hypertrophy', daysPerWeek: 3, sessionMinutes: 30, equipment: ['dumbbell'], injuries: [],
    })
    const target = sessionDays(routine)[0] ?? sessionDays(await week(request, user, day(7)))[0]
    const before = await week(request, user, target.date)

    const r = await adjust(request, user, routine.routineId, target.date, '오늘은 15분만 가능해')
    expect(r.status, r.text).toBe(200)
    expect(r.body.adjusted).toBe(true)
    expect(r.body.day.durationMinutes).toBeLessThanOrEqual(15)

    const after = await week(request, user, target.date)
    for (const d of after.days) {
      if (d.date === target.date) expect(d.durationMinutes).toBeLessThanOrEqual(15)
      else expect(d, `${d.date}는 바뀌지 않는다`).toEqual(before.days.find((b) => b.date === d.date))
    }
  })

  test('BB-WO-06 키워드 없는 문장 → 세션 유지, 예시와 함께 다시 입력 안내', async ({ request }) => {
    const user = users().wo
    const routine = await makeRoutine(request, user, {
      goal: 'hypertrophy', daysPerWeek: 3, sessionMinutes: 30, equipment: ['dumbbell'], injuries: [],
    })
    const target = sessionDays(routine)[0] ?? sessionDays(await week(request, user, day(7)))[0]
    const r = await adjust(request, user, routine.routineId, target.date, '그냥 잘 부탁해요')
    expect(r.status, r.text).toBe(200)
    expect(r.body.adjusted).toBe(false)
    expect(r.body.day.durationMinutes).toBe(target.durationMinutes)
    expect(r.body.day.exercises.map((e) => e.code)).toEqual(target.exercises.map((e) => e.code))
    expect(r.body.notices.join(' ')).toContain('15분')
  })

  test('BB-WO-07 다른 회원의 루틴은 조정할 수 없다 (404)', async ({ request }) => {
    const routine = await makeRoutine(request, users().wo, {
      goal: 'hypertrophy', daysPerWeek: 3, sessionMinutes: 30, equipment: ['dumbbell'], injuries: [],
    })
    const target = sessionDays(routine)[0] ?? sessionDays(await week(request, users().wo, day(7)))[0]
    const r = await adjust(request, users().other, routine.routineId, target.date, '오늘은 15분만 가능해')
    expect(r.status).toBe(404)
    expect(r.body.code).toBe('WORKOUT_003')
    expectSafeError(r)
    const mine = await week(request, users().wo, target.date)
    expect(mine.days.find((d) => d.date === target.date).durationMinutes).toBe(target.durationMinutes)
  })
})

test.describe('D18 안전 조정', () => {
  test('BB-WO-08 위험 신호(가슴 답답·어지러움) → 세션 변경 없이 119 안내, 시작 차단, 완료 기록 거부', async ({ request }) => {
    test.skip(isSundayInSeoul(), '일요일에는 오늘 세션이 없다 (주 6일 = 월~토)')
    const user = users().wosafe
    const { routine, today } = await todaySession(request, user)
    const r = await adjust(request, user, routine.routineId, today.date, '가슴이 답답하고 어지러워요')
    expect(r.status, r.text).toBe(200)
    expect(r.body.adjusted).toBe(false)
    expect(r.body.day.startBlocked).toBe(true)
    expect(r.body.notices.join(' ')).toContain('119')
    expect(r.body.day.exercises.map((e) => e.code)).toEqual(today.exercises.map((e) => e.code))

    const done = await record(request, user, { sessionId: today.sessionId, status: 'COMPLETED', actualMinutes: 30 })
    expect(done.status).toBe(409)
    expect(done.body.code).toBe('WORKOUT_007')
    expectSafeError(done)
    const skipped = await record(request, user, { sessionId: today.sessionId, status: 'SKIPPED', actualMinutes: 0 })
    expect(skipped.status, skipped.text).toBe(200)
    expect(skipped.body.status).toBe('SKIPPED')
  })

  test('BB-WO-09 "무릎이 아파요" → 그 세션에서 무릎 부담 운동이 빠진다', async ({ request }) => {
    test.skip(isSundayInSeoul(), '일요일에는 오늘 세션이 없다 (주 6일 = 월~토)')
    const user = users().wopain
    const { routine, today } = await todaySession(request, user)
    const r = await adjust(request, user, routine.routineId, today.date, '무릎이 아파요')
    expect(r.status, r.text).toBe(200)
    for (const code of codesOf(r.body.day)) expect(KNEE_LOAD_CODES, code).not.toContain(code)
  })

  test('BB-WO-10 입문(starter) 수준 → 강도 1 운동만, 운동당 2세트 이하 (장비를 모두 가져도)', async ({ request }) => {
    const user = users().wo
    const routine = await makeRoutine(request, user, {
      goal: 'loss', level: 'starter', daysPerWeek: 6, sessionMinutes: 60,
      equipment: ['barbell', 'dumbbell', 'kettlebell'], injuries: [],
    })
    const days = [...sessionDays(routine), ...sessionDays(await week(request, user, day(7)))]
    expect(days.length).toBeGreaterThan(0)
    for (const d of days) {
      for (const code of codesOf(d)) expect(INTENSITY_ABOVE_LOW_CODES, `${d.date} ${code}`).not.toContain(code)
      for (const item of d.exercises) expect(item.sets, `${d.date} ${item.code}`).toBeLessThanOrEqual(2)
    }
  })
})

test.describe('QA-31 운동 조건 프로필 변경', () => {
  test('BB-WO-11 프로필에서 바벨을 빼고 무릎 부상을 추가 → 저장값 유지, 새 루틴에 바벨·무릎 부담 운동 없음', async ({ request }) => {
    const user = users().wofit
    const saveFitness = async (equipment, injuries) => {
      const r = await call(request, 'PUT', '/api/v1/me/profile/details/fitness', {
        user, data: { workoutGoal: 'hypertrophy', workoutLevel: 'intermediate', workoutMinutes: 45, daysPerWeek: 4, equipment, injuries },
      })
      expect(r.status, r.text).toBe(200)
    }
    await saveFitness(['barbell', 'dumbbell'], [])
    await makeRoutine(request, user, {})
    await saveFitness(['dumbbell'], ['무릎'])

    const profile = await call(request, 'GET', '/api/v1/me/profile/details', { user })
    expect(profile.status).toBe(200)
    expect(profile.body.fitness.equipment).toEqual(['dumbbell'])
    expect(profile.body.fitness.injuries).toEqual(['무릎'])

    const routine = await makeRoutine(request, user, {})
    const days = [...sessionDays(routine), ...sessionDays(await week(request, user, day(7)))]
    expect(days.length).toBeGreaterThan(0)
    for (const d of days) {
      for (const code of codesOf(d)) {
        expect(EQUIPMENT_CODES.BARBELL, `${d.date} ${code}`).not.toContain(code)
        expect(KNEE_LOAD_CODES, `${d.date} ${code}`).not.toContain(code)
      }
    }
  })
})

test.describe('QA-33 운동 기록', () => {
  test('BB-WO-12 완료 → 일부로 정정, 중복 전송은 1건, 미래 완료는 거부, 주간 현황과 일치', async ({ request }) => {
    test.skip(isSundayInSeoul(), '일요일에는 오늘 세션이 없다 (주 6일 = 월~토)')
    const user = users().wolog
    const { today } = await todaySession(request, user)
    const future = sessionDays(await week(request, user, day(7)))[0]

    expect((await record(request, user, { sessionId: today.sessionId, status: 'COMPLETED', actualMinutes: 30 })).status).toBe(200)
    const partial = await record(request, user, { sessionId: today.sessionId, status: 'PARTIAL', actualMinutes: 12 })
    expect(partial.status, partial.text).toBe(200)
    expect(partial.body.status).toBe('PARTIAL')
    expect((await record(request, user, { sessionId: today.sessionId, status: 'PARTIAL', actualMinutes: 12 })).status).toBe(200)

    const rejected = await record(request, user, { sessionId: future.sessionId, status: 'COMPLETED', actualMinutes: 30 })
    expect(rejected.status).toBe(400)
    expect(rejected.body.code).toBe('WORKOUT_006')
    expectSafeError(rejected)

    const summary = await call(request, 'GET', `${LOG}/summary`, { user, params: { week: day(0) } })
    expect(summary.status, summary.text).toBe(200)
    const s = summary.body
    expect(s.items.filter((i) => i.sessionId === today.sessionId)).toHaveLength(1)
    const item = s.items.find((i) => i.sessionId === today.sessionId)
    expect(item.status).toBe('PARTIAL')
    expect(item.actualMinutes).toBe(12)
    expect(s.partialCount).toBe(1)
    expect(s.completedCount).toBe(0)
    expect(s.totalActualMinutes).toBe(12)
    expect(s.pendingCount).toBe(s.plannedSessions - 1)
    const futureWeek = await call(request, 'GET', `${LOG}/summary`, { user, params: { week: day(7) } })
    expect(futureWeek.body.items.some((i) => i.sessionId === future.sessionId && i.status)).toBe(false)
  })

  test('BB-WO-13 다른 회원의 세션에는 기록할 수 없다', async ({ request }) => {
    test.skip(isSundayInSeoul(), '일요일에는 오늘 세션이 없다 (주 6일 = 월~토)')
    const { today } = await todaySession(request, users().wolog)
    const r = await record(request, users().other, { sessionId: today.sessionId, status: 'COMPLETED', actualMinutes: 30 })
    expect(r.status).toBe(404)
    expect(r.body.code).toBe('WORKOUT_004')
    expectSafeError(r)
  })
})
