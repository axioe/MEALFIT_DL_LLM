// 백엔드 enum 값 → 화면에 보여줄 한글

export const ALLERGEN_MATCH_LABEL = {
  NAME: '이름', ALIAS: '별칭', INGREDIENT: '재료',
}

export const ALLERGEN_REASON_LABEL = {
  CONTAINS: '포함', MAY_CONTAIN: '확인 필요', NAME_MATCH: '이름 겹침',
}

export const MEAL_TYPE_LABEL = {
  BREAKFAST: '아침',
  LUNCH: '점심',
  DINNER: '저녁',
}

export const EXERCISE_FOCUS_LABEL = {
  UPPER_PUSH: '상체 밀기', UPPER_PULL: '상체 당기기', LOWER: '하체', CORE: '코어',
  FULL: '전신', CARDIO: '유산소', MOBILITY: '가동성',
}

/** 운동 세션 중심 부위 (SessionFocus 라벨과 같다) */
export const SESSION_FOCUS_LABEL = {
  FULL_BODY: '전신', UPPER: '상체', LOWER: '하체', CORE_CARDIO: '유산소·코어', DEFAULT: '기본 루틴', RECOVERY: '회복',
}

export const MUSCLE_LABEL = {
  NECK: '목', TRAPS: '승모근', SHOULDERS: '어깨', CHEST: '가슴', BICEPS: '이두', TRICEPS: '삼두', FOREARMS: '전완',
  ABS: '복근', OBLIQUES: '옆구리', LATS: '등(광배)', LOWER_BACK: '허리', GLUTES: '엉덩이',
  QUADS: '허벅지 앞', HAMSTRINGS: '허벅지 뒤', CALVES: '종아리',
}

export const EXERCISE_EQUIPMENT_LABEL = {
  BODYWEIGHT: '맨몸', MAT: '매트', DUMBBELL: '덤벨', BAND: '밴드',
  PULLUP_BAR: '철봉', FOAM_ROLLER: '폼롤러', KETTLEBELL: '케틀벨', BARBELL: '바벨',
}

export const MEAL_PLAN_STATUS_LABEL = {
  DRAFT: '추천 초안',
  CONFIRMED: '식단 확정',
  CANCELED: '취소됨',
}

export const STORAGE_LABEL = {
  FRIDGE: '냉장',
  FREEZER: '냉동',
  PANTRY: '실온',
}

export const EXPIRATION_LABEL = {
  NORMAL: '정상',
  IMMINENT: '기한 임박',
  TODAY: '오늘 만료',
  EXPIRED: '기한 경과',
  UNKNOWN: '기한 미등록',
}

export const INTAKE_STATUS_LABEL = {
  PLANNED: '먹기 전',
  EATEN: '먹었어요',
  SKIPPED: '건너뛰었어요',
}

export const SHOPPING_ITEM_STATUS_LABEL = {
  NEEDED: '구매 필요',
  PARTIAL: '일부 구매',
  PURCHASED: '구매 완료',
}

export const LOT_STATUS_LABEL = {
  ACTIVE: '보관 중',
  DEPLETED: '다 썼어요',
  DISPOSED: '버렸어요',
}

export const INVENTORY_TRANSACTION_TYPE_LABEL = {
  STOCK_IN: '입고',
  COOK_DEDUCT: '조리 차감',
  COOK_RESTORE: '조리 취소 복원',
  ADJUST: '수량 수정',
  DISPOSE: '폐기',
}
