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
