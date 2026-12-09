import { formatKoreanDate, formatWeekday } from '../lib/date.js'
import { MUSCLE, MUSCLE_ROLE, SESSION_FOCUS, WORKOUT_LOG_STATUS } from '../lib/enums.js'
import { EXERCISE_EQUIPMENT_LABEL, EXERCISE_FOCUS_LABEL, MUSCLE_LABEL, SESSION_FOCUS_LABEL } from '../lib/labels.js'

/** 완료한 운동 기록 수 */
export function countCompletedDays(logs) {
  return logs.filter((log) => log.completed).length
}

/** 이번 주 운동 진행률(%): 완료한 날 ÷ 운동일(휴식일 제외), 최대 100 */
export function weeklyProgress(routine, logs) {
  const completedDays = countCompletedDays(logs)
  const exerciseDays = routine.filter((day) => !day.isRestDay).length || 1
  return Math.min(100, Math.round((completedDays / exerciseDays) * 100))
}

/** 월요일 = 0 인 요일 번호 */
export function mondayBasedDayIndex(date = new Date()) {
  return (date.getDay() + 6) % 7
}

/** 운동 세션 카드·수정 폼 초기화 키 (주간 요약이 늦게 도착하거나 저장 후 갱신되면 상태를 다시 맞춘다) */
export function routineDayKey(day, saved) {
  return [
    day?.sessionId ?? '',
    day?.date ?? '',
    day?.durationMinutes ?? '',
    saved?.status ?? '',
    saved?.actualMinutes ?? '',
  ].join('|')
}

/** 운동 기록 폼 초기값: 저장된 기록을 우선하고, 위험 차단 세션은 SKIPPED로 고정한다 */
export function initialWorkoutLogForm(day, saved) {
  const blocked = Boolean(day?.startBlocked)
  return {
    status: blocked ? 'SKIPPED' : (saved?.status ?? 'COMPLETED'),
    minutes: String(saved?.actualMinutes || day?.durationMinutes || ''),
  }
}

/**
 * 운동 화면에서 "이번 주 루틴 만들기"를 보여 줄지.
 * 활성 루틴이 없거나, 루틴 기간(plannedUntil, 'YYYY-MM-DD')이 오늘보다 앞서 끝났으면 새로 만들어야 한다.
 * 기간이 끝난 루틴도 상태는 ACTIVE로 남아 routineId가 오므로 routineId만 보면 버튼이 숨어 버린다.
 */
export function needsNewRoutine(routine, today) {
  if (!routine?.routineId) return true
  return Boolean(routine.plannedUntil) && routine.plannedUntil < today
}

/** 운동 시간 칩에 보여 줄 분 (백엔드 WorkoutConditions.ALLOWED_MINUTES와 같다). */
export const SESSION_MINUTE_OPTIONS = [15, 30, 45, 60]

/**
 * 시간 칩 목록. 허용 값 4개는 항상 보여 주고, 예전 데이터처럼 허용 값이 아닌 현재 시간이 오면 그 값도 넣는다.
 * (예전에는 [15, 30, 현재값]이라 60분 세션을 15분으로 바꾸면 60분 칩이 사라졌다)
 */
export function sessionMinuteOptions(current) {
  const values = new Set(SESSION_MINUTE_OPTIONS)
  if (Number.isInteger(current) && current > 0) values.add(current)
  return [...values].sort((a, b) => a - b)
}

/** 세션 부위 코드(LOWER 등)를 한글로. 모르는 값은 그대로 보여 준다. */
export function sessionFocusLabel(focusArea) {
  return SESSION_FOCUS_LABEL[focusArea] ?? focusArea ?? ''
}

/** 운동 부위 조정 칩. prompt는 백엔드 문장 해석(KeywordInterpreter)이 알아듣는 문장이다. */
export const FOCUS_ADJUST_OPTIONS = Object.freeze([
  { focus: SESSION_FOCUS.UPPER, label: '상체', prompt: '상체 운동으로 변경' },
  { focus: SESSION_FOCUS.LOWER, label: '하체', prompt: '하체 운동으로 변경' },
  { focus: SESSION_FOCUS.RECOVERY, label: '회복', prompt: '회복 운동으로 변경' },
])

/** 기록 폼에서 보여 줄 단계 이름 (세션 계획 순서: 준비 → 본운동 → 마무리) */
const PHASES = [['WARM_UP', 'warmUp', '준비 운동'], ['MAIN', 'exercises', '본운동'], ['COOL_DOWN', 'coolDown', '마무리']]

/** 시간형 운동처럼 세트가 0으로 온 계획도 1세트로 센다 (백엔드 WorkoutLogService.plannedSetsOf와 같다). */
function plannedSetsOf(row) {
  return Math.max(1, Number(row?.sets) || 0)
}

/**
 * 운동별 기록 목록. 세션 계획 순서(서버 저장 순서)와 같아야 서버가 받아 준다.
 * 저장된 운동별 결과가 같은 운동 목록이면 그 세트 수로 채우고, 아니면 계획 세트(다 함)로 시작한다.
 */
export function exerciseChecklist(day, savedResults) {
  const rows = PHASES.flatMap(([phase, field, phaseLabel]) => (day?.[field] ?? []).map((row) => ({
    phase, phaseLabel, code: row.code, name: row.name, plannedSets: plannedSetsOf(row),
  })))
  const sameList = Array.isArray(savedResults) && savedResults.length === rows.length
    && savedResults.every((saved, i) => saved.code === rows[i].code)
  return rows.map((row, i) => ({ ...row, key: `${row.code}-${i}`, doneSets: sameList ? Math.min(row.plannedSets, Math.max(0, savedResults[i].doneSets)) : row.plannedSets }))
}

/** 실제 세트 수를 0 ~ 계획 세트 사이 정수로 맞춘다. */
export function clampDoneSets(value, plannedSets) {
  const n = Math.round(Number(value))
  if (!Number.isFinite(n)) return 0
  return Math.min(plannedSets, Math.max(0, n))
}

/** 운동별 결과로 상태를 정한다 (백엔드 WorkoutLogItem.deriveStatus와 같은 규칙). */
export function deriveLogStatus(rows) {
  const done = rows.reduce((sum, row) => sum + row.doneSets, 0)
  if (done === 0) return WORKOUT_LOG_STATUS.SKIPPED
  return rows.every((row) => row.doneSets >= row.plannedSets) ? WORKOUT_LOG_STATUS.COMPLETED : WORKOUT_LOG_STATUS.PARTIAL
}

/** 한 운동·세트 수와 건너뛴 운동 이름. 세트를 하나도 안 한 운동만 "건너뛴 운동"이다. */
export function exerciseProgress(rows) {
  const list = rows ?? []
  return {
    doneExercises: list.filter((row) => row.doneSets > 0).length,
    totalExercises: list.length,
    doneSets: list.reduce((sum, row) => sum + row.doneSets, 0),
    plannedSets: list.reduce((sum, row) => sum + row.plannedSets, 0),
    skippedNames: list.filter((row) => row.doneSets === 0).map((row) => row.name),
  }
}

/** 기록 문구. 예) "운동 4개 중 3개 · 세트 6/8 · 건너뜀: 바벨 컬". 운동별 기록이 없으면 빈 문자열. */
export function exerciseProgressText(rows) {
  if (!rows?.length) return ''
  const p = exerciseProgress(rows)
  return [`운동 ${p.totalExercises}개 중 ${p.doneExercises}개`, `세트 ${p.doneSets}/${p.plannedSets}`,
    p.skippedNames.length && p.skippedNames.length < p.totalExercises ? `건너뜀: ${p.skippedNames.join(', ')}` : null]
    .filter(Boolean).join(' · ')
}

/** 기록 저장 요청 본문. 건너뜀이면 시간은 0으로 보낸다. */
export function buildLogBody(sessionId, rows, actualMinutes) {
  const skipped = deriveLogStatus(rows) === WORKOUT_LOG_STATUS.SKIPPED
  return {
    sessionId,
    actualMinutes: skipped ? 0 : Number(actualMinutes),
    exerciseResults: rows.map((row) => ({ code: row.code, doneSets: row.doneSets })),
  }
}

// [운동교체] 시작 전 운동 바꾸기

/** [운동추가] 화면 칸 이름(warmUp 등)의 단계 코드(WARM_UP 등) */
export function phaseOfField(field) {
  return PHASES.find(([, name]) => name === field)?.[0] ?? null
}

/** 화면 세 칸(준비·본운동·마무리) 안의 i번째 운동이 세션 전체 목록에서 몇 번째인지 (서버 index). */
export function sessionExerciseIndex(day, field, i) {
  let offset = 0
  for (const [, name] of PHASES) {
    if (name === field) return offset + i
    offset += day?.[name]?.length ?? 0
  }
  return -1
}

/** 분량 문구. 예) "3세트 · 10회", "1세트 · 60초" */
export function exerciseDoseText(row) {
  return [row?.sets > 0 && row.sets + '세트', row?.reps > 0 && row.reps + '회', row?.seconds > 0 && row.seconds + '초'].filter(Boolean).join(' · ')
}

/** 후보 설명. 예) "상체 밀기 · 덤벨 · 3세트 · 10회 · 같은 부위" */
export function alternativeDetailText(alt) {
  return [EXERCISE_FOCUS_LABEL[alt.focusArea] ?? alt.focusArea, EXERCISE_EQUIPMENT_LABEL[alt.equipment] ?? alt.equipment,
    exerciseDoseText(alt), alt.sameArea ? '같은 부위' : null].filter(Boolean).join(' · ')
}

/** [운동삭제] 이 칸의 운동을 뺄 수 있는지. 본운동은 하나 이상 남아야 한다 (백엔드와 같은 규칙). */
export function canRemoveExercise(day, field) {
  return field !== 'exercises' || (day?.exercises?.length ?? 0) > 1
}

/** [운동교체] 후보 한 페이지 개수 */
export const ALTERNATIVES_PAGE_SIZE = 5

/**
 * 목록을 페이지로 나눈다. page는 1부터이고, 범위를 벗어나면 첫·마지막 페이지로 맞춘다.
 * 예) 12개, 5개씩, page 3 → items 11~12번째, totalPages 3
 */
export function paginate(list, page, size = ALTERNATIVES_PAGE_SIZE) {
  const all = list ?? []
  const totalPages = Math.max(1, Math.ceil(all.length / size))
  const current = Math.min(totalPages, Math.max(1, Math.trunc(Number(page)) || 1))
  return { items: all.slice((current - 1) * size, current * size), page: current, totalPages }
}

/**
 * [운동근육] 근육 그림에 칠할 운동 코드. selectedCode가 그날 운동에 있으면 그 운동 하나,
 * 없으면 본운동 전체(준비·마무리 스트레칭까지 넣으면 거의 온몸이 칠해져 구분이 안 된다).
 */
export function muscleTargetCodes(day, selectedCode) {
  const all = [...(day?.warmUp ?? []), ...(day?.exercises ?? []), ...(day?.coolDown ?? [])]
  if (selectedCode && all.some((row) => row.code === selectedCode)) return [selectedCode]
  return (day?.exercises ?? []).map((row) => row.code)
}

/**
 * [운동근육] 운동 코드들이 자극하는 근육 → 'PRIMARY' | 'SECONDARY'.
 * muscleList는 API 응답([{ code, primary, secondary }]). 한 운동이라도 주요로 쓰면 주요가 이긴다.
 */
export function highlightedMuscles(muscleList, codes) {
  const byCode = new Map((muscleList ?? []).map((row) => [row.code, row]))
  const result = {}
  for (const code of codes ?? []) {
    const row = byCode.get(code)
    if (!row) continue
    for (const muscle of row.secondary ?? []) {
      if (!result[muscle]) result[muscle] = MUSCLE_ROLE.SECONDARY
    }
    for (const muscle of row.primary ?? []) result[muscle] = MUSCLE_ROLE.PRIMARY
  }
  return result
}

/** [운동근육] 칠한 근육을 그림 아래 글로: { primary: '가슴 · 삼두', secondary: '어깨' } (MUSCLE 순서) */
export function muscleSummary(highlight) {
  const pick = (role) => Object.values(MUSCLE).filter((m) => highlight?.[m] === role).map((m) => MUSCLE_LABEL[m]).join(' · ')
  return { primary: pick(MUSCLE_ROLE.PRIMARY), secondary: pick(MUSCLE_ROLE.SECONDARY) }
}

/** [운동근육] 라벨 지도 픽셀 값((근육 순서+1)×16) → 근육 코드. 0이거나 모르는 값이면 null */
export function muscleOfLabel(value) {
  const order = Math.round(value / 16) - 1
  return order >= 0 ? Object.values(MUSCLE)[order] ?? null : null
}

/** [운동근육] 칠하는 색 [r, g, b, a]: 주요는 진한 주황, 보조는 연한 주황 */
export const MUSCLE_FILL = Object.freeze({
  [MUSCLE_ROLE.PRIMARY]: Object.freeze([234, 88, 12, 200]),
  [MUSCLE_ROLE.SECONDARY]: Object.freeze([251, 170, 90, 190]),
})

/**
 * [운동근육] 라벨 지도(RGBA 바이트, R 채널에 라벨 값)에서 칠할 근육 픽셀만 색을 넣은 RGBA 바이트.
 * 나머지는 투명이라 그림 위에 겹치면 근육 윤곽선 안쪽만 칠해진다.
 */
export function muscleLayerPixels(labelRgba, highlight) {
  const out = new Uint8ClampedArray(labelRgba.length)
  const colorByValue = new Map()
  for (let i = 0; i < labelRgba.length; i += 4) {
    const value = labelRgba[i]
    if (value === 0) continue
    let color = colorByValue.get(value)
    if (color === undefined) {
      const role = highlight?.[muscleOfLabel(value)]
      color = role ? MUSCLE_FILL[role] : null
      colorByValue.set(value, color)
    }
    if (color) out.set(color, i)
  }
  return out
}

/**
 * [첫 주] 루틴 시작일(startDate) 전 날짜인지. 가입·루틴 생성 전이라 계획이 없는 날이며 휴식일이 아니다.
 * (요일은 주당 일수별로 고정이라, 주 중간에 루틴을 만들면 지나간 요일은 빠진다)
 */
export function isBeforeRoutineStart(routine, date) {
  return Boolean(routine?.startDate && date) && date < routine.startDate
}

/** [첫 주] 요일 칩 옆 짧은 표시: 시작 전 / 휴식 / 없음 */
export function dayChipNote(routine, day) {
  if (isBeforeRoutineStart(routine, day?.date)) return '시작 전'
  if (day?.isRestDay) return '휴식'
  return ''
}

/** [첫 주] 운동이 없는 날 카드 문구. today는 'YYYY-MM-DD' */
export function emptyDayText(routine, day, today) {
  if (isBeforeRoutineStart(routine, day?.date)) {
    return { title: '루틴 시작 전이에요', description: formatKoreanDate(routine.startDate) + '부터 루틴이 시작돼요. 그 전 날짜에는 운동 계획이 없어요.' }
  }
  if (day?.isRestDay) {
    return { title: day.date === today ? '오늘은 쉬는 날이에요' : '이날은 쉬는 날이에요', description: '다른 요일을 선택하면 그날의 루틴을 볼 수 있어요.' }
  }
  return { title: '이날은 예정된 운동이 없어요', description: '다른 요일을 선택하면 그날의 루틴을 볼 수 있어요.' }
}

/**
 * [첫 주] 루틴을 시작한 주에 운동일이 주당 일수보다 적을 때 안내 문구 (아니면 '').
 * 예) 주 4일(월·화·목·금)을 수요일에 만들면 이번 주는 목·금 2일만 있다.
 */
export function firstWeekNotice(routine) {
  const days = routine?.days ?? []
  const target = routine?.daysPerWeek
  if (!routine?.startDate || !target || !days.some((day) => day.date === routine.startDate)) return ''
  const planned = days.filter((day) => day.sessionId && !day.isRestDay)
  if (planned.length >= target) return ''
  const start = formatWeekday(routine.startDate)
  const next = '다음 주부터 주 ' + target + '일로 운동해요.'
  if (planned.length === 0) return '이번 주는 ' + start + '부터 시작해 남은 운동일이 없어요. ' + next
  const names = planned.map((day) => formatWeekday(day.date).slice(0, 1)).join('·')
  return '이번 주는 ' + start + '부터 시작해 ' + names + ' ' + planned.length + '일만 있어요. ' + next
}
