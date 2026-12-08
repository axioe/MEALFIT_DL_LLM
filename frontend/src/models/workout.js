import { SESSION_FOCUS } from '../lib/enums.js'
import { SESSION_FOCUS_LABEL } from '../lib/labels.js'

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
