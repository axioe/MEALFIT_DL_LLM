// 백엔드 enum과 같은 값을 쓴다 (backend: domain/**/*Status.java 등).
// 문자열을 직접 쓰지 말고 MEAL_PLAN_STATUS.CONFIRMED 처럼 이 상수를 쓴다 (오타 방지).

export const STORAGE_LOCATION = Object.freeze({ FRIDGE: 'FRIDGE', FREEZER: 'FREEZER', PANTRY: 'PANTRY' })
export const LOT_STATUS = Object.freeze({ ACTIVE: 'ACTIVE', DEPLETED: 'DEPLETED', DISPOSED: 'DISPOSED' })
export const EXPIRATION_STATUS = Object.freeze({
  NORMAL: 'NORMAL',
  IMMINENT: 'IMMINENT',
  TODAY: 'TODAY',
  EXPIRED: 'EXPIRED',
  UNKNOWN: 'UNKNOWN',
})
export const INVENTORY_TRANSACTION_TYPE = Object.freeze({
  STOCK_IN: 'STOCK_IN',
  COOK_DEDUCT: 'COOK_DEDUCT',
  COOK_RESTORE: 'COOK_RESTORE',
  ADJUST: 'ADJUST',
  DISPOSE: 'DISPOSE',
})

export const SHOPPING_ITEM_STATUS = Object.freeze({ NEEDED: 'NEEDED', PARTIAL: 'PARTIAL', PURCHASED: 'PURCHASED' })

export const SEARCH_TYPE = Object.freeze({
  RECIPE: 'RECIPE', INVENTORY: 'INVENTORY', MEAL_PLAN: 'MEAL_PLAN',
  SHOPPING: 'SHOPPING', EXERCISE: 'EXERCISE', WORKOUT: 'WORKOUT',
})

/** 운동 세션 중심 부위 (backend: workout/model/SessionFocus.java) */
export const SESSION_FOCUS = Object.freeze({
  FULL_BODY: 'FULL_BODY', UPPER: 'UPPER', LOWER: 'LOWER',
  CORE_CARDIO: 'CORE_CARDIO', DEFAULT: 'DEFAULT', RECOVERY: 'RECOVERY',
})

/** 운동 기록 상태 (backend: workout/entity/WorkoutLogStatus.java) */
export const WORKOUT_LOG_STATUS = Object.freeze({ COMPLETED: 'COMPLETED', PARTIAL: 'PARTIAL', SKIPPED: 'SKIPPED' })

/** 운동이 자극하는 근육 (backend: V23 exercise_catalog_muscles.muscle) */
export const MUSCLE = Object.freeze({
  NECK: 'NECK', TRAPS: 'TRAPS', SHOULDERS: 'SHOULDERS', CHEST: 'CHEST', BICEPS: 'BICEPS', TRICEPS: 'TRICEPS',
  FOREARMS: 'FOREARMS', ABS: 'ABS', OBLIQUES: 'OBLIQUES', LATS: 'LATS', LOWER_BACK: 'LOWER_BACK', GLUTES: 'GLUTES',
  QUADS: 'QUADS', HAMSTRINGS: 'HAMSTRINGS', CALVES: 'CALVES',
})

/** 근육 자극 정도: 주로 쓰는 근육 / 보조 근육 */
export const MUSCLE_ROLE = Object.freeze({ PRIMARY: 'PRIMARY', SECONDARY: 'SECONDARY' })

export const MEAL_TYPE = Object.freeze({ BREAKFAST: 'BREAKFAST', LUNCH: 'LUNCH', DINNER: 'DINNER' })
export const MEAL_PLAN_STATUS = Object.freeze({ DRAFT: 'DRAFT', CONFIRMED: 'CONFIRMED', CANCELED: 'CANCELED' })
export const COOKING_STATUS = Object.freeze({ COOKED: 'COOKED', RESTORED: 'RESTORED' })
export const INTAKE_STATUS = Object.freeze({ PLANNED: 'PLANNED', EATEN: 'EATEN', SKIPPED: 'SKIPPED' })

/** AI 생성 / 검증된 로컬 대체 / 시드 */
export const RECIPE_SOURCE = Object.freeze({
  AI_GENERATED: 'AI_GENERATED',
  LOCAL_FALLBACK: 'LOCAL_FALLBACK',
  SEED: 'SEED',
})

/** 운동 자세 판별 응답 상태 (PoseAnalysisResponse.status): 판정 / 재촬영 안내 */
export const POSE_ANALYSIS_STATUS = Object.freeze({ OK: 'OK', RETAKE: 'RETAKE' })

export const ALLERGEN_LEGAL_STATUS = Object.freeze({ CURRENT: 'CURRENT', PROPOSED: 'PROPOSED' })

/** [소셜로그인] 백엔드 SocialProvider registrationId와 일치하는 상수 */
export const SOCIAL_PROVIDER = Object.freeze({
  GOOGLE: 'google',
  NAVER: 'naver',
  KAKAO: 'kakao',
})
