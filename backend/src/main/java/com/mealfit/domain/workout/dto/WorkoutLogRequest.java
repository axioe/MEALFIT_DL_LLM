package com.mealfit.domain.workout.dto;

import com.mealfit.domain.workout.entity.WorkoutLogStatus;
import jakarta.validation.Valid;
import jakarta.validation.constraints.DecimalMax;
import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.Digits;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import java.math.BigDecimal;
import java.util.List;

/**
 * 운동 완료·일부·건너뜀 기록 요청 (FR-WORK-03, BR-18). 중량 단위는 kg.
 * exerciseResults(운동별 실제 세트 수)를 보내면 상태는 서버가 운동별 결과로 정하고 status는 무시한다.
 * exerciseResults를 보내지 않으면 예전처럼 status가 필수다.
 */
// [운동기록]
public record WorkoutLogRequest(
    @NotNull(message = "운동 세션 ID는 필수입니다.")
    Long sessionId,
    WorkoutLogStatus status,
    Integer actualMinutes,
    @DecimalMin(value = "0.00", message = "중량은 0kg 이상이어야 합니다.")
    @DecimalMax(value = "9999.99", message = "중량은 9999.99kg 이하로 입력해 주세요.")
    @Digits(integer = 4, fraction = 2, message = "중량은 소수 둘째 자리까지 입력할 수 있습니다.")
    BigDecimal weightKg,
    @Valid
    @Size(max = 50, message = "운동은 50개까지 기록할 수 있습니다.")
    List<ItemResult> exerciseResults
) {

    /** 세션 계획 순서대로 운동 한 개의 실제 세트 수. */
    public record ItemResult(
        @NotBlank(message = "운동 코드는 필수입니다.")
        String code,
        @NotNull(message = "운동별 실제 세트 수는 필수입니다.")
        @Min(value = 0, message = "실제 세트 수는 0 이상이어야 합니다.")
        Integer doneSets
    ) {
    }
}
