package com.mealfit.domain.workout.entity;

import com.mealfit.domain.workout.model.Phase;
import jakarta.persistence.Column;
import jakarta.persistence.Embeddable;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import java.util.List;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;

/**
 * 운동 기록 안의 운동 한 개 결과 (workout_log_items). 계획 세트 중 실제로 한 세트 수를 남긴다.
 * 이름·계획 세트는 기록 시점 세션 계획의 사본이다.
 */
// [운동기록]
@Getter
@Embeddable
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class WorkoutLogItem {

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private Phase phase;

    @Column(name = "exercise_code", nullable = false, length = 50)
    private String exerciseCode;

    @Column(name = "exercise_name", nullable = false, length = 100)
    private String exerciseName;

    @Column(name = "planned_sets", nullable = false)
    private int plannedSets;

    @Column(name = "done_sets", nullable = false)
    private int doneSets;

    public WorkoutLogItem(Phase phase, String exerciseCode, String exerciseName, int plannedSets, int doneSets) {
        this.phase = phase;
        this.exerciseCode = exerciseCode;
        this.exerciseName = exerciseName;
        this.plannedSets = plannedSets;
        this.doneSets = doneSets;
    }

    public boolean isFullyDone() {
        return doneSets >= plannedSets;
    }

    /**
     * 운동별 결과로 세션 상태를 정한다.
     * 한 세트도 안 했으면 SKIPPED, 모든 운동을 계획 세트만큼 했으면 COMPLETED, 그 사이는 PARTIAL.
     */
    public static WorkoutLogStatus deriveStatus(List<WorkoutLogItem> items) {
        int done = items.stream().mapToInt(WorkoutLogItem::getDoneSets).sum();
        if (done == 0) {
            return WorkoutLogStatus.SKIPPED;
        }
        return items.stream().allMatch(WorkoutLogItem::isFullyDone)
            ? WorkoutLogStatus.COMPLETED : WorkoutLogStatus.PARTIAL;
    }
}
