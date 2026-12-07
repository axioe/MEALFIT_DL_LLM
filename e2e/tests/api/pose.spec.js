// 운동 자세 판별 블랙박스 테스트 (MEALFIT-130, PRD QA-35 · NFR-SEC-05, FR-WORK-05)
// 케이스 ID(BB-PO-nn)는 결과서에 운동 항목이 들어가기 전 임시 번호다.
//
// 실행 방식 세 가지 (README "운동 자세 판별" 참고)
// - 기본: 백엔드 자세 판별 플래그 꺼짐(AI_POSE_ENABLED 없음) → 꺼짐 동작만 확인
// - E2E_POSE=1: 백엔드를 AI_POSE_ENABLED=true, AI_SERVICE_URL=http://127.0.0.1:<스텁 포트>로 띄운다.
//   테스트가 그 포트에 테스트용 AI 응답 서버를 열어 Spring의 검증·전달·오류 변환을 확인한다 (판정 품질은 확인하지 않음).
// - E2E_POSE=1 + E2E_POSE_REAL=1: AI_SERVICE_URL을 실제 ai-service(배포 모델)로 두고 지원 목록과 사람 없는 입력만 확인한다.
import { createServer } from 'node:http'
import { once } from 'node:events'
import { test, expect } from '@playwright/test'
import { call, day, expectSafeError, users } from '../helpers.js'

const EXERCISES = '/api/v1/workout/pose-exercises'
const ANALYZE = '/api/v1/workout/pose-analyses'
const POSE_ON = process.env.E2E_POSE === '1'
const REAL = process.env.E2E_POSE_REAL === '1'
const STUB_PORT = Number(process.env.E2E_AI_STUB_PORT ?? 59999)

const STUB_EXERCISE = '스쿼트'
const STUB_CONDITIONS = ['무릎 방향', '허리 중립']
const joint = () => [0.5, 0.5, 0, 0.9]
const personFrame = () => Array.from({ length: 33 }, joint)
const frames = (n, make = personFrame) => Array.from({ length: n }, make)
const analyze = (request, user, data) => call(request, 'POST', ANALYZE, { user, data })

test('BB-PO-01 로그인하지 않으면 자세 판별 API를 쓸 수 없다', async ({ request }) => {
  expect((await call(request, 'GET', EXERCISES)).status).toBe(401)
  expect((await call(request, 'POST', ANALYZE, { data: { exercise: STUB_EXERCISE, fps: 15, frames: frames(32) } })).status).toBe(401)
})

test('BB-PO-02 자세 판별 플래그가 꺼져 있으면 503(준비 중)이고 운동 루틴·기록 API는 그대로 동작한다', async ({ request }) => {
  test.skip(POSE_ON, '백엔드를 AI_POSE_ENABLED=true로 띄운 실행에서는 확인하지 않는다')
  const user = users().pose
  for (const r of [await call(request, 'GET', EXERCISES, { user }), await analyze(request, user, { exercise: STUB_EXERCISE, fps: 15, frames: frames(32) })]) {
    expect(r.status).toBe(503)
    expect(r.body.code).toBe('WORKOUT_POSE_003')
    expectSafeError(r)
  }
  const routine = await call(request, 'POST', '/api/v1/workout-routines/recommend', {
    user, data: { goal: 'health', daysPerWeek: 3, sessionMinutes: 30, equipment: [], injuries: [], startDate: day(0) },
  })
  expect(routine.status, routine.text).toBe(201)
  expect((await call(request, 'GET', '/api/v1/workout-logs/summary', { user, params: { week: day(0) } })).status).toBe(200)
})

test.describe('플래그 켬 + 테스트용 AI 응답 서버', () => {
  test.skip(!POSE_ON || REAL, 'E2E_POSE=1(스텁 사용)일 때만 실행')

  const received = []
  let mode = 'ok'
  let server

  // 첫 케이스(BB-PO-03)는 AI 서비스가 없는 상태를 본다. 서버는 그 뒤에 연다.
  test.afterAll(async () => {
    if (!server) return
    server.closeAllConnections()
    if (server.listening) await new Promise((resolve) => server.close(resolve))
  })

  async function startStub() {
    if (server) return
    server = createServer((req, res) => {
      let body = ''
      req.on('data', (chunk) => { body += chunk })
      req.on('end', () => {
        const json = (status, data) => { res.writeHead(status, { 'Content-Type': 'application/json' }); res.end(JSON.stringify(data)) }
        if (req.method === 'GET' && req.url === '/ai/pose/exercises') {
          return json(200, { modelVersion: 'stub-1', exercises: [{ name: STUB_EXERCISE, conditions: STUB_CONDITIONS }] })
        }
        if (req.method !== 'POST' || req.url !== '/ai/pose/analyze') return json(404, { code: 'NOT_FOUND' })
        const parsed = JSON.parse(body)
        received.push({ headers: req.headers, body: parsed })
        if (mode === 'broken') return json(200, { exercise: STUB_EXERCISE, status: 'OK', modelVersion: 'stub-1', repCount: 2, reps: [], conditions: [] })
        if (parsed.frames.every((f) => f === null)) {
          return json(200, { exercise: parsed.exercise, status: 'RETAKE', retakeCode: 'POSE_NO_PERSON', modelVersion: 'stub-1', repCount: 0, reps: [], conditions: [], notice: '참고용' })
        }
        const results = STUB_CONDITIONS.map((name, i) => ({ name, probability: i === 0 ? 0.9 : 0.2, correct: i === 0 }))
        return json(200, {
          exercise: parsed.exercise, status: 'OK', retakeCode: null, modelVersion: 'stub-1', repCount: 1,
          reps: [{ index: 1, startFrame: 0, endFrame: parsed.frames.length - 1, conditions: results }],
          conditions: STUB_CONDITIONS.map((name, i) => ({
            name, correctReps: i === 0 ? 1 : 0, totalReps: 1, accuracy: 0.8, accuracyBasis: 'EXTERNAL', feedback: `${name} 확인`,
          })),
          notice: '참고용 판정입니다.',
        })
      })
    })
    server.listen(STUB_PORT, '127.0.0.1')
    await once(server, 'listening')
  }

  test('BB-PO-03 AI 서비스에 연결할 수 없으면 503으로 안내하고 내부 오류를 드러내지 않는다', async ({ request }) => {
    const r = await call(request, 'GET', EXERCISES, { user: users().pose })
    expect(r.status).toBe(503)
    expect(r.body.code).toBe('WORKOUT_POSE_003')
    expectSafeError(r)
    expect(r.text).not.toContain('127.0.0.1')
  })

  test('BB-PO-04 지원 운동 목록을 운동명·조건 이름으로 돌려준다', async ({ request }) => {
    await startStub()
    const r = await call(request, 'GET', EXERCISES, { user: users().pose })
    expect(r.status, r.text).toBe(200)
    expect(r.body.modelVersion).toBe('stub-1')
    expect(r.body.exercises).toEqual([{ name: STUB_EXERCISE, conditions: STUB_CONDITIONS }])
  })

  test('BB-PO-05 잘못된 입력(fps·관절 수·값 범위·길이)은 400으로 거부하고 AI 서비스로 보내지 않는다', async ({ request }) => {
    await startStub()
    const before = received.length
    const cases = {
      'fps 4': { exercise: STUB_EXERCISE, fps: 4, frames: frames(32) },
      'fps 31': { exercise: STUB_EXERCISE, fps: 31, frames: frames(32) },
      '프레임 없음': { exercise: STUB_EXERCISE, fps: 15, frames: [] },
      '관절 32개': { exercise: STUB_EXERCISE, fps: 15, frames: frames(32, () => Array.from({ length: 32 }, joint)) },
      'visibility 1.5': { exercise: STUB_EXERCISE, fps: 15, frames: frames(32, () => Array.from({ length: 33 }, () => [0.5, 0.5, 0, 1.5])) },
      '좌표 11': { exercise: STUB_EXERCISE, fps: 15, frames: frames(32, () => Array.from({ length: 33 }, () => [11, 0.5, 0, 0.9])) },
      '61초(5fps 305프레임)': { exercise: STUB_EXERCISE, fps: 5, frames: frames(305) },
      '운동명 없음': { exercise: '', fps: 15, frames: frames(32) },
    }
    for (const [name, data] of Object.entries(cases)) {
      const r = await analyze(request, users().pose, data)
      expect(r.status, name).toBe(400)
      expect(r.body.code, name).toBe('WORKOUT_POSE_001')
      expectSafeError(r)
    }
    expect(received.length).toBe(before)
  })

  test('BB-PO-06 지원하지 않는 운동은 400으로 거부하고 AI 서비스로 보내지 않는다', async ({ request }) => {
    await startStub()
    const before = received.length
    const r = await analyze(request, users().pose, { exercise: '물구나무서기', fps: 15, frames: frames(32) })
    expect(r.status).toBe(400)
    expect(r.body.code).toBe('WORKOUT_POSE_002')
    expectSafeError(r)
    expect(received.length).toBe(before)
  })

  test('BB-PO-07 판정 결과를 그대로 전달하고, AI 서비스에는 운동·fps·좌표만 보낸다 (영상·이미지·사용자 식별값 없음)', async ({ request }) => {
    await startStub()
    const user = users().pose
    const r = await analyze(request, user, {
      exercise: STUB_EXERCISE, fps: 15, frames: frames(32),
      userId: 1, email: user.email, video: 'data:video/mp4;base64,AAAA', image: 'data:image/png;base64,AAAA',
    })
    expect(r.status, r.text).toBe(200)
    expect(r.body.status).toBe('OK')
    expect(r.body.repCount).toBe(1)
    expect(r.body.conditions.map((c) => c.name)).toEqual(STUB_CONDITIONS)
    expect(r.body.conditions[0]).toMatchObject({ correctReps: 1, totalReps: 1, accuracyBasis: 'EXTERNAL' })
    expect(r.body.notice).toContain('참고용')

    const sent = received.at(-1)
    expect(Object.keys(sent.body).sort()).toEqual(['exercise', 'fps', 'frames'])
    expect(sent.body.frames).toHaveLength(32)
    expect(sent.headers.authorization).toBeUndefined()
    expect(sent.headers.cookie).toBeUndefined()
    expect(JSON.stringify(sent)).not.toContain(user.email)
  })

  test('BB-PO-08 사람이 없는 입력은 재촬영 안내(RETAKE·POSE_NO_PERSON)로 전달한다', async ({ request }) => {
    await startStub()
    const r = await analyze(request, users().pose, { exercise: STUB_EXERCISE, fps: 15, frames: frames(32, () => null) })
    expect(r.status, r.text).toBe(200)
    expect(r.body).toMatchObject({ status: 'RETAKE', retakeCode: 'POSE_NO_PERSON', repCount: 0, conditions: [] })
  })

  test('BB-PO-09 AI 응답이 형식에 맞지 않으면 사용자에게 보내지 않고 502로 안내한다', async ({ request }) => {
    await startStub()
    mode = 'broken'
    try {
      const r = await analyze(request, users().pose, { exercise: STUB_EXERCISE, fps: 15, frames: frames(32) })
      expect(r.status).toBe(502)
      expect(r.body.code).toBe('WORKOUT_POSE_005')
      expectSafeError(r)
    } finally {
      mode = 'ok'
    }
  })
})

test('BB-PO-11 실제 ai-service: 지원 운동 41종을 돌려주고 사람 없는 입력은 재촬영 안내한다', async ({ request }) => {
  test.skip(!POSE_ON || !REAL, 'E2E_POSE=1, E2E_POSE_REAL=1(실제 ai-service 연결)일 때만 실행')
  const user = users().pose
  const list = await call(request, 'GET', EXERCISES, { user })
  expect(list.status, list.text).toBe(200)
  expect(list.body.modelVersion).toBeTruthy()
  expect(list.body.exercises).toHaveLength(41)
  for (const item of list.body.exercises) expect(item.conditions.length, item.name).toBeGreaterThan(0)

  const r = await analyze(request, user, { exercise: list.body.exercises[0].name, fps: 15, frames: frames(32, () => null) })
  expect(r.status, r.text).toBe(200)
  expect(r.body).toMatchObject({ status: 'RETAKE', retakeCode: 'POSE_NO_PERSON', repCount: 0 })
})
