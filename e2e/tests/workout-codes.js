// 운동 사전(V10__create_exercise_catalog.sql) 기준 코드 묶음. 블랙박스 테스트는 DB를 보지 않으므로 응답의 운동 코드만으로 판단한다.
// 사전 시드를 바꾸면 이 목록도 함께 고친다.

/** 장비별 운동 코드 (맨몸·덤벨 외 장비) */
export const EQUIPMENT_CODES = {
  BARBELL: ['BB_CURL', 'BB_DEADLIFT', 'BB_LUNGE', 'BB_OHP', 'BB_ROW', 'BB_SQUAT'],
  BAND: ['BAND_CHEST_PRESS', 'BAND_PULL_APART', 'BAND_ROW'],
  KETTLEBELL: ['KB_DEADLIFT', 'KB_SWING'],
  PULLUP_BAR: ['HANGING_KNEE_RAISE', 'PULLUP'],
  FOAM_ROLLER: ['FOAM_ROLL_BACK'],
}

/** 무릎 부담 운동 (D18 ② KNEE) */
export const KNEE_LOAD_CODES = [
  'JUMPING_JACK', 'QUAD_STRETCH', 'CHILD_POSE', 'BW_SQUAT', 'CHAIR_SQUAT', 'FORWARD_LUNGE', 'BACKWARD_LUNGE',
  'JUMP_SQUAT', 'STANDING_KNEE_UP', 'BURPEE', 'HIGH_KNEES', 'DB_GOBLET_SQUAT', 'BB_SQUAT', 'BB_LUNGE',
]

/** 강도 2(MID) 이상 운동. 입문(starter)은 강도 상한 1이라 이 운동이 나오면 안 된다 (D18 ①) */
export const INTENSITY_ABOVE_LOW_CODES = [
  'BACKWARD_LUNGE', 'BB_OHP', 'BICYCLE_CRUNCH', 'BW_SQUAT', 'DB_FLOOR_PRESS', 'DB_GOBLET_SQUAT', 'DB_RDL', 'DB_ROW',
  'FORWARD_LUNGE', 'HANGING_KNEE_RAISE', 'HIGH_KNEES', 'HIP_THRUST', 'JUMPING_JACK', 'KB_DEADLIFT', 'LYING_LEG_RAISE',
  'MOUNTAIN_CLIMBER', 'PLANK', 'PUSHUP', 'SCISSOR_CROSS', 'STANDING_KNEE_UP',
  'BB_DEADLIFT', 'BB_LUNGE', 'BB_ROW', 'BB_SQUAT', 'BURPEE', 'JUMP_SQUAT', 'KB_SWING', 'PULLUP',
]

/** 맨몸·덤벨이 아닌 장비 운동 전체 */
export const NON_DUMBBELL_CODES = Object.values(EQUIPMENT_CODES).flat()

/** 하루 세션의 준비·본·마무리 운동 코드 */
export const codesOf = (day) => ['warmUp', 'exercises', 'coolDown'].flatMap((phase) => (day[phase] ?? []).map((item) => item.code))

/** 세션이 있는 날만 */
export const sessionDays = (routine) => routine.days.filter((d) => d.sessionId != null)
