import test from 'node:test'
import assert from 'node:assert/strict'
import { ALTERNATIVES_PAGE_SIZE, dayChipNote, emptyDayText, firstWeekNotice, isBeforeRoutineStart, MUSCLE_FILL, highlightedMuscles, muscleLayerPixels, muscleOfLabel, muscleSummary, muscleTargetCodes, phaseOfField, FOCUS_ADJUST_OPTIONS, alternativeDetailText, paginate, buildLogBody, canRemoveExercise, exerciseDoseText, sessionExerciseIndex, clampDoneSets, deriveLogStatus, exerciseChecklist, exerciseProgress, exerciseProgressText, needsNewRoutine, sessionFocusLabel, sessionMinuteOptions } from '../src/models/workout.js'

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

// [운동기록] 운동별 수행 기록
const DAY = {
  warmUp: [{ code: 'JUMPING_JACK', name: '점핑잭', sets: 1, seconds: 60 }],
  exercises: [{ code: 'KNEE_PUSHUP', name: '니푸쉬업', sets: 3, reps: 10 }, { code: 'BARBELL_CURL', name: '바벨 컬', sets: 3, reps: 10 }],
  coolDown: [{ code: 'CHEST_STRETCH', name: '가슴 스트레칭', sets: 0, seconds: 60 }],
}

test('운동별 기록 목록은 준비 → 본운동 → 마무리 순서이고 처음엔 계획 세트를 다 한 상태다', () => {
  const rows = exerciseChecklist(DAY)
  assert.deepEqual(rows.map(r => r.code), ['JUMPING_JACK', 'KNEE_PUSHUP', 'BARBELL_CURL', 'CHEST_STRETCH'])
  assert.deepEqual(rows.map(r => r.phase), ['WARM_UP', 'MAIN', 'MAIN', 'COOL_DOWN'])
  assert.deepEqual(rows.map(r => r.doneSets), [1, 3, 3, 1])
  assert.equal(rows[3].plannedSets, 1, '세트 0으로 온 시간형 운동도 1세트로 센다')
  assert.equal(new Set(rows.map(r => r.key)).size, 4)
})

test('저장된 운동별 결과가 같은 목록이면 그 세트로 채우고, 목록이 바뀌었으면 무시한다', () => {
  const saved = [{ code: 'JUMPING_JACK', doneSets: 0 }, { code: 'KNEE_PUSHUP', doneSets: 2 }, { code: 'BARBELL_CURL', doneSets: 9 }, { code: 'CHEST_STRETCH', doneSets: 1 }]
  assert.deepEqual(exerciseChecklist(DAY, saved).map(r => r.doneSets), [0, 2, 3, 1])
  assert.deepEqual(exerciseChecklist(DAY, saved.slice(1)).map(r => r.doneSets), [1, 3, 3, 1])
  assert.deepEqual(exerciseChecklist(DAY, []).map(r => r.doneSets), [1, 3, 3, 1])
})

test('실제 세트 수는 0 ~ 계획 세트 정수로 맞춘다', () => {
  assert.equal(clampDoneSets(-1, 3), 0)
  assert.equal(clampDoneSets(5, 3), 3)
  assert.equal(clampDoneSets('2', 3), 2)
  assert.equal(clampDoneSets('abc', 3), 0)
})

test('운동별 결과로 완료·일부 수행·건너뜀을 정한다', () => {
  const rows = exerciseChecklist(DAY)
  assert.equal(deriveLogStatus(rows), 'COMPLETED')
  assert.equal(deriveLogStatus(rows.map((r, i) => i === 2 ? { ...r, doneSets: 0 } : r)), 'PARTIAL')
  assert.equal(deriveLogStatus(rows.map((r, i) => i === 1 ? { ...r, doneSets: 2 } : r)), 'PARTIAL')
  assert.equal(deriveLogStatus(rows.map(r => ({ ...r, doneSets: 0 }))), 'SKIPPED')
})

test('무엇을 얼마나 건너뛰었는지 문구로 보여 준다', () => {
  const rows = exerciseChecklist(DAY).map((r, i) => i === 2 ? { ...r, doneSets: 0 } : i === 1 ? { ...r, doneSets: 2 } : r)
  assert.deepEqual(exerciseProgress(rows), { doneExercises: 3, totalExercises: 4, doneSets: 4, plannedSets: 8, skippedNames: ['바벨 컬'] })
  assert.equal(exerciseProgressText(rows), '운동 4개 중 3개 · 세트 4/8 · 건너뜀: 바벨 컬')
  assert.equal(exerciseProgressText(rows.map(r => ({ ...r, doneSets: 0 }))), '운동 4개 중 0개 · 세트 0/8')
  assert.equal(exerciseProgressText([]), '')
  assert.equal(exerciseProgressText(undefined), '')
})

test('기록 요청 본문은 운동별 세트를 계획 순서대로 보내고, 건너뜀이면 시간을 0으로 보낸다', () => {
  const rows = exerciseChecklist(DAY).map((r, i) => i === 2 ? { ...r, doneSets: 1 } : r)
  assert.deepEqual(buildLogBody(7, rows, '15'), {
    sessionId: 7, actualMinutes: 15,
    exerciseResults: [{ code: 'JUMPING_JACK', doneSets: 1 }, { code: 'KNEE_PUSHUP', doneSets: 3 }, { code: 'BARBELL_CURL', doneSets: 1 }, { code: 'CHEST_STRETCH', doneSets: 1 }],
  })
  assert.equal(buildLogBody(7, rows.map(r => ({ ...r, doneSets: 0 })), '15').actualMinutes, 0)
})

// [운동교체] 시작 전 운동 바꾸기
test('화면 칸 안의 운동 위치를 세션 전체 위치(서버 index)로 바꾼다', () => {
  assert.equal(sessionExerciseIndex(DAY, 'warmUp', 0), 0)
  assert.equal(sessionExerciseIndex(DAY, 'exercises', 0), 1)
  assert.equal(sessionExerciseIndex(DAY, 'exercises', 1), 2)
  assert.equal(sessionExerciseIndex(DAY, 'coolDown', 0), 3)
  assert.equal(sessionExerciseIndex({ exercises: [{}], coolDown: [{}] }, 'coolDown', 0), 1)
  assert.equal(sessionExerciseIndex(DAY, 'unknown', 0), -1)
})

test('기록 목록 순서와 서버 index가 같다', () => {
  const rows = exerciseChecklist(DAY)
  assert.equal(rows[sessionExerciseIndex(DAY, 'exercises', 1)].code, 'BARBELL_CURL')
  assert.equal(rows[sessionExerciseIndex(DAY, 'coolDown', 0)].code, 'CHEST_STRETCH')
})

test('분량과 후보 설명 문구', () => {
  assert.equal(exerciseDoseText({ sets: 3, reps: 10 }), '3세트 · 10회')
  assert.equal(exerciseDoseText({ sets: 1, seconds: 60 }), '1세트 · 60초')
  assert.equal(alternativeDetailText({ focusArea: 'UPPER_PUSH', equipment: 'DUMBBELL', sets: 3, reps: 10, sameArea: true }), '상체 밀기 · 덤벨 · 3세트 · 10회 · 같은 부위')
  assert.equal(alternativeDetailText({ focusArea: 'NEW_AREA', equipment: 'BODYWEIGHT', sets: 1, seconds: 30, sameArea: false }), 'NEW_AREA · 맨몸 · 1세트 · 30초')
})

// [운동삭제]
test('본운동은 하나 이상 남아야 해서 마지막 본운동은 뺄 수 없다', () => {
  assert.equal(canRemoveExercise(DAY, 'exercises'), true)
  assert.equal(canRemoveExercise({ exercises: [{ code: 'A' }] }, 'exercises'), false)
  assert.equal(canRemoveExercise({ warmUp: [{ code: 'W' }], exercises: [{ code: 'A' }] }, 'warmUp'), true)
  assert.equal(canRemoveExercise(DAY, 'coolDown'), true)
})

test('후보는 5개씩 페이지로 나누고, 범위를 벗어난 페이지는 첫·마지막으로 맞춘다', () => {
  const list = Array.from({ length: 12 }, (_, i) => i + 1)
  assert.equal(ALTERNATIVES_PAGE_SIZE, 5)
  assert.deepEqual(paginate(list, 1), { items: [1, 2, 3, 4, 5], page: 1, totalPages: 3 })
  assert.deepEqual(paginate(list, 3), { items: [11, 12], page: 3, totalPages: 3 })
  assert.equal(paginate(list, 9).page, 3)
  assert.equal(paginate(list, 0).page, 1)
  assert.deepEqual(paginate(Array.from({ length: 20 }, (_, i) => i), 4).items, [15, 16, 17, 18, 19])
  assert.deepEqual(paginate([], 1), { items: [], page: 1, totalPages: 1 })
  assert.deepEqual(paginate(undefined, 2), { items: [], page: 1, totalPages: 1 })
})

// [운동추가]
test('화면 칸 이름을 서버 단계 코드로 바꾼다', () => {
  assert.equal(phaseOfField('warmUp'), 'WARM_UP')
  assert.equal(phaseOfField('exercises'), 'MAIN')
  assert.equal(phaseOfField('coolDown'), 'COOL_DOWN')
  assert.equal(phaseOfField('other'), null)
})

// [운동근육] 근육 그림 색칠
test('muscleTargetCodes: 고른 운동이 그날 있으면 그 운동만, 아니면 본운동 전체', () => {
  const day = { warmUp: [{ code: 'W1' }], exercises: [{ code: 'M1' }, { code: 'M2' }], coolDown: [{ code: 'C1' }] }
  assert.deepEqual(muscleTargetCodes(day, null), ['M1', 'M2'])
  assert.deepEqual(muscleTargetCodes(day, 'C1'), ['C1'])
  assert.deepEqual(muscleTargetCodes(day, 'GONE'), ['M1', 'M2'])
  assert.deepEqual(muscleTargetCodes(undefined, 'X'), [])
})

test('highlightedMuscles: 주요가 보조보다 우선하고 모르는 코드는 건너뛴다', () => {
  const list = [
    { code: 'PUSH', primary: ['CHEST'], secondary: ['TRICEPS', 'SHOULDERS'] },
    { code: 'DIP', primary: ['TRICEPS'], secondary: ['CHEST'] },
  ]
  assert.deepEqual(highlightedMuscles(list, ['PUSH']), { CHEST: 'PRIMARY', TRICEPS: 'SECONDARY', SHOULDERS: 'SECONDARY' })
  assert.deepEqual(highlightedMuscles(list, ['PUSH', 'DIP', 'NONE']), { CHEST: 'PRIMARY', TRICEPS: 'PRIMARY', SHOULDERS: 'SECONDARY' })
  assert.deepEqual(highlightedMuscles(undefined, ['PUSH']), {})
})

test('muscleSummary: 근육 순서대로 한글로 묶는다', () => {
  assert.deepEqual(muscleSummary({ TRICEPS: 'PRIMARY', CHEST: 'PRIMARY', SHOULDERS: 'SECONDARY' }), { primary: '가슴 · 삼두', secondary: '어깨' })
  assert.deepEqual(muscleSummary({}), { primary: '', secondary: '' })
})

test('muscleOfLabel: 라벨 값은 (근육 순서+1)×16이고 0·범위 밖은 근육이 아니다', () => {
  assert.equal(muscleOfLabel(16), 'NECK')
  assert.equal(muscleOfLabel(64), 'CHEST')
  assert.equal(muscleOfLabel(240), 'CALVES')
  assert.equal(muscleOfLabel(63), 'CHEST')
  assert.equal(muscleOfLabel(0), null)
  assert.equal(muscleOfLabel(255), null)
})

test('muscleLayerPixels: 고른 근육 픽셀만 역할 색으로 칠하고 나머지는 투명', () => {
  // 픽셀 4개: 가슴(64), 삼두(96), 종아리(240), 근육 아님(0)
  const labels = new Uint8ClampedArray([64, 64, 64, 255, 96, 96, 96, 255, 240, 240, 240, 255, 0, 0, 0, 255])
  const out = muscleLayerPixels(labels, { CHEST: 'PRIMARY', TRICEPS: 'SECONDARY' })
  assert.deepEqual([...out.slice(0, 4)], [...MUSCLE_FILL.PRIMARY])
  assert.deepEqual([...out.slice(4, 8)], [...MUSCLE_FILL.SECONDARY])
  assert.deepEqual([...out.slice(8, 16)], [0, 0, 0, 0, 0, 0, 0, 0])
})

// [첫 주] 주 중간(수요일)에 주 4일(월·화·목·금) 루틴을 만든 경우
const WEEK = (overrides = {}) => ({
  startDate: '2026-12-09',
  daysPerWeek: 4,
  days: [
    { date: '2026-12-07', isRestDay: false, sessionId: null },
    { date: '2026-12-08', isRestDay: false, sessionId: null },
    { date: '2026-12-09', isRestDay: true, sessionId: null },
    { date: '2026-12-10', isRestDay: false, sessionId: 11 },
    { date: '2026-12-11', isRestDay: false, sessionId: 12 },
    { date: '2026-12-12', isRestDay: true, sessionId: null },
    { date: '2026-12-13', isRestDay: true, sessionId: null },
  ],
  ...overrides,
})

test('루틴 시작일 전 날짜는 휴식일이 아니라 시작 전으로 표시한다', () => {
  const routine = WEEK()
  assert.equal(isBeforeRoutineStart(routine, '2026-12-08'), true)
  assert.equal(isBeforeRoutineStart(routine, '2026-12-09'), false)
  assert.equal(isBeforeRoutineStart({}, '2026-12-08'), false)
  assert.deepEqual(routine.days.map((day) => dayChipNote(routine, day)), ['시작 전', '시작 전', '휴식', '', '', '휴식', '휴식'])
})

test('운동 없는 날 카드: 시작 전 / 오늘·다른 날 휴식 문구를 구분한다', () => {
  const routine = WEEK()
  const [mon, , wed, , , sat] = routine.days
  assert.equal(emptyDayText(routine, mon, '2026-12-09').title, '루틴 시작 전이에요')
  assert.match(emptyDayText(routine, mon, '2026-12-09').description, /12월 9일.*부터 루틴이 시작돼요/)
  assert.equal(emptyDayText(routine, wed, '2026-12-09').title, '오늘은 쉬는 날이에요')
  assert.equal(emptyDayText(routine, sat, '2026-12-09').title, '이날은 쉬는 날이에요')
  assert.equal(emptyDayText(routine, { date: '2026-12-10', isRestDay: false }, '2026-12-09').title, '이날은 예정된 운동이 없어요')
})

test('시작한 주에 운동일이 모자라면 첫 주 안내를 보여 준다', () => {
  assert.equal(firstWeekNotice(WEEK()), '이번 주는 수요일부터 시작해 목·금 2일만 있어요. 다음 주부터 주 4일로 운동해요.')
  const none = WEEK({ startDate: '2026-12-12', days: WEEK().days.map((day) => ({ ...day, sessionId: null })) })
  assert.equal(firstWeekNotice(none), '이번 주는 토요일부터 시작해 남은 운동일이 없어요. 다음 주부터 주 4일로 운동해요.')
})

test('운동일이 다 있거나 시작한 주가 아니면 첫 주 안내가 없다', () => {
  const full = WEEK({ startDate: '2026-12-07', days: WEEK().days.map((day, i) => [0, 1, 3, 4].includes(i) ? { ...day, sessionId: 20 + i, isRestDay: false } : day) })
  assert.equal(firstWeekNotice(full), '')
  assert.equal(firstWeekNotice(WEEK({ startDate: '2026-12-01' })), '')
  assert.equal(firstWeekNotice(undefined), '')
})
