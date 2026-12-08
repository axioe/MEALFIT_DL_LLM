package com.mealfit.domain.workout.service;

import com.mealfit.domain.workout.dto.ExerciseMusclesResponse;
import com.mealfit.domain.workout.repository.ExerciseCatalogRepository;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** [운동근육] 운동별 자극 근육 조회 (운동 화면 근육 그림 표시용). 사전 약 60개라 한 번에 준다. */
@Service
@RequiredArgsConstructor
public class ExerciseMuscleService {

    static final String PRIMARY = "PRIMARY";

    private final ExerciseCatalogRepository catalogRepository;

    @Transactional(readOnly = true)
    public List<ExerciseMusclesResponse> allMuscles() {
        Map<String, List<String>> primary = new LinkedHashMap<>();
        Map<String, List<String>> secondary = new LinkedHashMap<>();
        for (Object[] row : catalogRepository.findActiveMuscleRows()) {
            String code = (String) row[0];
            String muscle = (String) row[1];
            primary.computeIfAbsent(code, key -> new ArrayList<>());
            secondary.computeIfAbsent(code, key -> new ArrayList<>());
            (PRIMARY.equals(row[2]) ? primary : secondary).get(code).add(muscle);
        }
        return primary.keySet().stream()
            .map(code -> new ExerciseMusclesResponse(code, List.copyOf(primary.get(code)), List.copyOf(secondary.get(code))))
            .toList();
    }
}
