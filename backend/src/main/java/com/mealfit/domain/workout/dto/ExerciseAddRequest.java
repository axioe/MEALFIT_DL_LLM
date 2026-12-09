package com.mealfit.domain.workout.dto;

import com.mealfit.domain.workout.model.Phase;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;

/** [운동추가] 시작 전 운동 넣기 요청. phase 칸(준비 운동·본운동·마무리)의 끝에 넣는다. */
public record ExerciseAddRequest(
    @NotNull(message = "운동을 넣을 칸은 필수입니다.")
    Phase phase,
    @NotBlank(message = "넣을 운동 코드는 필수입니다.")
    String code
) {
}
