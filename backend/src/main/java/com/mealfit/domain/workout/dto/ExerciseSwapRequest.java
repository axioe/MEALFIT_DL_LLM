package com.mealfit.domain.workout.dto;

import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;

/**
 * 시작 전 운동 한 개 바꾸기 요청.
 * index는 세션 운동 목록(준비 → 본운동 → 마무리) 안의 위치, currentCode는 화면이 본 그 자리의 운동 코드다.
 * 다른 화면에서 이미 바뀐 세션이면 currentCode가 달라 거절한다.
 */
// [운동교체]
public record ExerciseSwapRequest(
    @NotNull(message = "바꿀 운동 위치는 필수입니다.")
    @Min(value = 0, message = "바꿀 운동 위치가 올바르지 않습니다.")
    Integer index,
    @NotBlank(message = "지금 운동 코드는 필수입니다.")
    String currentCode,
    @NotBlank(message = "새 운동 코드는 필수입니다.")
    String newCode
) {
}
