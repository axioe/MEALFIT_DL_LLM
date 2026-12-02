package com.mealfit.domain.intake.service;

import com.mealfit.domain.intake.dto.CalendarResponse;
import com.mealfit.domain.intake.repository.CalendarRepository;
import com.mealfit.domain.workout.service.WorkoutLogService;
import com.mealfit.global.exception.BusinessException;
import com.mealfit.global.exception.ErrorCode;
import java.time.LocalDate;
import java.time.temporal.ChronoUnit;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@RequiredArgsConstructor
public class CalendarService {
    private final CalendarRepository calendar;
    private final WorkoutLogService workouts;

    @Transactional(readOnly = true)
    public CalendarResponse get(Long userId, LocalDate from, LocalDate to) {
        long days = ChronoUnit.DAYS.between(from, to);
        if (days < 0 || days >= 42) throw new BusinessException(ErrorCode.INVALID_INPUT, "달력 조회 기간은 1~42일이어야 합니다.");
        return new CalendarResponse(calendar.meals(userId, from, to), workouts.getLogs(userId, from, to));
    }
}
