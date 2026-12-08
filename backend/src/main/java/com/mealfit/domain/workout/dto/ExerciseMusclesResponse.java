package com.mealfit.domain.workout.dto;

import java.util.List;

/**
 * [운동근육] 운동 한 개가 자극하는 근육. primary는 주로 쓰는 근육, secondary는 보조 근육이다.
 * 근육 값: NECK, TRAPS, SHOULDERS, CHEST, BICEPS, TRICEPS, FOREARMS, ABS, OBLIQUES, LATS, LOWER_BACK, GLUTES,
 * QUADS, HAMSTRINGS, CALVES. 화면 그림 표시용(참고)이며 안전 판정에는 쓰지 않는다.
 */
public record ExerciseMusclesResponse(
    String code,
    List<String> primary,
    List<String> secondary
) {
}
