package com.mealfit.domain.workout.dto;

import com.mealfit.domain.workout.entity.WorkoutLogItem;
import java.util.List;

/** 운동별 수행 결과 응답. 운동별로 기록하지 않은 예전 기록은 빈 목록이다. */
// [운동기록]
public record WorkoutLogItemResponse(
    String phase,
    String code,
    String name,
    int plannedSets,
    int doneSets
) {
    public static WorkoutLogItemResponse from(WorkoutLogItem item) {
        return new WorkoutLogItemResponse(item.getPhase().name(), item.getExerciseCode(), item.getExerciseName(),
            item.getPlannedSets(), item.getDoneSets());
    }

    public static List<WorkoutLogItemResponse> listOf(List<WorkoutLogItem> items) {
        return items.stream().map(WorkoutLogItemResponse::from).toList();
    }
}
