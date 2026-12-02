package com.mealfit.domain.inventory.controller;
import com.mealfit.domain.inventory.service.ExpiryPredictionService;
import com.mealfit.domain.inventory.entity.InventoryExpiryEvent;
import com.mealfit.global.web.CurrentUserId;
import io.swagger.v3.oas.annotations.Operation;
import org.springframework.web.bind.annotation.*;
import java.util.List;
import lombok.RequiredArgsConstructor;

@RestController @RequestMapping("/api/v1/inventory") @RequiredArgsConstructor
public class ExpiryPredictionController {
    private final ExpiryPredictionService service;
    // 사용자 확인용 제안만 생성하며 재고를 저장하지 않음.
    @Operation(summary="보관 권장 기간·날짜 추정", description="사용자 기한이 없는 활성 로트만 지원합니다. 기준표 출처·적용 조건을 반환하며 조회만으로 저장하지 않습니다.")
    @PostMapping("/expiry-predictions")
    public ExpiryPredictionService.Response predict(@CurrentUserId Long user, @RequestBody ExpiryPredictionService.Request request) {
        return service.predict(user,request);
    }
    // 기한 조건 변경과 수락 이력을 사용자별로 조회함.
    @GetMapping("/lots/{id}/expiry-events")
    public List<InventoryExpiryEvent> history(@CurrentUserId Long user,@PathVariable Long id) {
        return service.history(user,id);
    }
}
