package com.mealfit.domain.workout.dto;

/**
 * 바꿔 넣을 수 있는 운동 후보. 이 운동으로 바꿔도 세션이 서버 검증(장비·부상·강도·시간)을 통과한다.
 * sameArea는 지금 운동과 같은 부위인지 (같은 부위 후보가 먼저 온다).
 */
// [운동교체]
public record ExerciseAlternativeResponse(
    String code,
    String name,
    String focusArea,
    String equipment,
    int intensity,
    int sets,
    Integer reps,
    Integer seconds,
    boolean sameArea
) {
}
