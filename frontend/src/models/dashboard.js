import { EXPIRATION_STATUS, LOT_STATUS, SHOPPING_ITEM_STATUS } from '../lib/enums.js'

// 기한이 급한 순서: 경과 → 오늘 → 임박
const EXPIRING = [EXPIRATION_STATUS.EXPIRED, EXPIRATION_STATUS.TODAY, EXPIRATION_STATUS.IMMINENT]

// [대시보드] 오늘의 운동 상태 상수 (FR-DASH-04, QA-32)
export const WORKOUT_DAY_STATE = {
  SESSION: 'SESSION',
  REST_DAY: 'REST_DAY',
  NO_ROUTINE: 'NO_ROUTINE',
}

export const WORKOUT_LOG_STATUS_LABEL = {
  COMPLETED: '완료',
  PARTIAL: '일부 수행',
  SKIPPED: '건너뜀',
}

/** 보관 중인 재고 묶음 중 기한 경과·오늘·임박인 것만 급한 순서로 고른다 */
export function pickExpiringLots(inventory) {
  return inventory.groups
    .flatMap((group) => group.lots)
    .filter((lot) => lot.status === LOT_STATUS.ACTIVE && EXPIRING.includes(lot.expirationStatus))
    .sort(
      (a, b) =>
        EXPIRING.indexOf(a.expirationStatus) - EXPIRING.indexOf(b.expirationStatus) ||
        String(a.expiryDate).localeCompare(String(b.expiryDate)),
    )
}

/** 식단·냉장고·장보기 응답을 대시보드 응답 형식(GET /dashboard)으로 묶는다 */
export function buildDashboard({ date, meals, inventory, shoppingItems }) {
  return {
    date,
    meals,
    expiringLots: pickExpiringLots(inventory),
    shortages: shoppingItems.filter((item) => item.status !== SHOPPING_ITEM_STATUS.PURCHASED),
  }
}

/** [대시보드] GET /api/v1/dashboard의 workout 요약을 화면 표시용 모델로 정리한다 (FR-DASH-04, QA-32). */
export function summarizeWorkoutCard(workout) {
  const weeklyPlanned = workout?.weeklyPlannedSessions ?? 0
  const weeklyCompleted = workout?.weeklyCompletedCount ?? 0
  const weeklyMinutes = workout?.weeklyTotalActualMinutes ?? 0
  const weeklyLabel = weeklyPlanned > 0
    ? `이번 주 완료 ${weeklyCompleted}/${weeklyPlanned}회 · 총 ${weeklyMinutes}분`
    : null

  if (!workout || workout.state === WORKOUT_DAY_STATE.NO_ROUTINE) {
    return {
      state: WORKOUT_DAY_STATE.NO_ROUTINE,
      badge: '루틴 없음',
      title: '아직 이번 주 운동 루틴이 없어요',
      description: '내 설정의 운동 조건으로 주간 루틴을 만들어 보세요.',
      logLabel: null,
      weeklyLabel,
      ctaLabel: '루틴 만들기',
      ctaTo: '/workout',
    }
  }

  if (workout.state === WORKOUT_DAY_STATE.REST_DAY) {
    return {
      state: WORKOUT_DAY_STATE.REST_DAY,
      badge: '휴식일',
      title: '오늘은 쉬는 날이에요',
      description: '충분히 회복한 뒤 다음 운동일에 이어서 진행해 보세요.',
      logLabel: null,
      weeklyLabel,
      ctaLabel: '주간 루틴 보기',
      ctaTo: '/workout',
    }
  }

  const logText = workout.logStatus ? WORKOUT_LOG_STATUS_LABEL[workout.logStatus] ?? workout.logStatus : null
  const logLabel = logText
    ? `${logText}${workout.actualMinutes > 0 ? ` · ${workout.actualMinutes}분` : ''}`
    : null

  return {
    state: WORKOUT_DAY_STATE.SESSION,
    badge: workout.startBlocked ? '시작 제한' : logText ? `기록 · ${logText}` : '오늘 운동',
    title: workout.title || '오늘의 운동 세션',
    description: [
      workout.focusArea,
      workout.plannedMinutes != null ? `${workout.plannedMinutes}분` : null,
      workout.totalExerciseCount > 0 ? `${workout.totalExerciseCount}종목` : null,
    ].filter(Boolean).join(' · '),
    mainExerciseNames: workout.mainExerciseNames ?? [],
    adjustNote: workout.adjustNote ?? null,
    startBlocked: Boolean(workout.startBlocked),
    logLabel,
    weeklyLabel,
    ctaLabel: logText ? '운동 기록 보기' : '운동 시작하기',
    ctaTo: '/workout',
  }
}
