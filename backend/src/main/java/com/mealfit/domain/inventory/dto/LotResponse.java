package com.mealfit.domain.inventory.dto;

import com.mealfit.domain.inventory.entity.ExpirationStatus;
import com.mealfit.domain.inventory.entity.InventoryLot;
import com.mealfit.domain.inventory.entity.LotStatus;
import com.mealfit.domain.inventory.entity.StorageLocation;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.LocalDateTime;

public record LotResponse(
        Long id, String ingredientName, BigDecimal quantity, String unit, LocalDate expiryDate,
        StorageLocation storageLocation, BigDecimal minStockQty, LotStatus status,
        ExpirationStatus expirationStatus, String memo, LocalDateTime createdAt, LocalDateTime updatedAt,
        String expirySource, LocalDate predictedExpiryDate, String expiryModelVersion,
        LocalDate stockedOn, Boolean isOpened, LocalDate openedDate,
        com.mealfit.domain.inventory.entity.StockInSource stockInSource, long conditionVersion,
        boolean expiryReviewRequired, ExpirationStatus predictedExpirationStatus
) {
    // 기존 저장 컬럼을 유지하며 기준표 버전을 명확한 응답 이름으로 제공함.
    @com.fasterxml.jackson.annotation.JsonProperty("referenceVersion")
    public String referenceVersion() { return expiryModelVersion; }

    public static LotResponse from(InventoryLot lot, LocalDate today) {
        return new LotResponse(lot.getId(), lot.getIngredientName(), lot.getQuantity(), lot.getUnit(),
                lot.getExpiryDate(), lot.getStorageLocation(), lot.getMinStockQty(), lot.getStatus(),
                lot.expirationStatus(today), lot.getMemo(), lot.getCreatedAt(), lot.getUpdatedAt(),
                lot.getExpirySource(), lot.getPredictedExpiryDate(), lot.getExpiryModelVersion(),
                lot.getStockedOn(), lot.getIsOpened(), lot.getOpenedDate(), lot.getStockInSource(),
                lot.getConditionVersion(), lot.isExpiryReviewRequired(),
                ExpirationStatus.of(lot.getPredictedExpiryDate(), today));
    }
}
