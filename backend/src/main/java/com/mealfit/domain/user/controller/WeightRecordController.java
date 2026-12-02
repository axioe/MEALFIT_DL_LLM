package com.mealfit.domain.user.controller;

import com.mealfit.domain.user.dto.WeightRecord;
import com.mealfit.domain.user.service.WeightRecordService;
import com.mealfit.global.web.CurrentUserId;
import io.swagger.v3.oas.annotations.Operation;
import jakarta.validation.Valid;
import java.time.LocalDate;
import java.util.List;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/v1/me/weights")
@RequiredArgsConstructor
public class WeightRecordController {
    private final WeightRecordService service;

    @Operation(summary = "내 체중 기록 날짜순 조회")
    @GetMapping
    public List<WeightRecord> list(@CurrentUserId Long userId) {
        return service.list(userId);
    }

    @Operation(summary = "날짜별 체중 기록 등록·수정")
    @PutMapping("/{date}")
    public WeightRecord save(@CurrentUserId Long userId, @PathVariable LocalDate date,
                             @Valid @RequestBody WeightRecord.Input input) {
        return service.save(userId, date, input);
    }

    @Operation(summary = "내 날짜별 체중 기록 삭제")
    @DeleteMapping("/{date}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void delete(@CurrentUserId Long userId, @PathVariable LocalDate date) {
        service.delete(userId, date);
    }
}
