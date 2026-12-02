package com.mealfit.domain.inventory.entity;

import com.mealfit.global.common.BaseTimeEntity;
import com.mealfit.global.exception.BusinessException;
import com.mealfit.global.exception.ErrorCode;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.math.BigDecimal;
import java.time.LocalDate;
import lombok.AccessLevel;
import lombok.Builder;
import lombok.Getter;
import lombok.NoArgsConstructor;

/**
 * 재고 묶음(같은 재료라도 기한·보관 위치가 다르면 별도 묶음).
 * 수량 변경은 반드시 InventoryTransaction 이력과 같은 트랜잭션에서 한다.
 */
@Getter
@Entity
@Table(name = "inventory_lots")
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class InventoryLot extends BaseTimeEntity {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "user_id", nullable = false)
    private Long userId;

    @Column(name = "ingredient_name", nullable = false, length = 100)
    private String ingredientName;

    @Column(nullable = false, precision = 12, scale = 3)
    private BigDecimal quantity;

    @Column(nullable = false, length = 20)
    private String unit;

    @Column(name = "expiry_date")
    private LocalDate expiryDate;

    @Enumerated(EnumType.STRING)
    @Column(name = "storage_location", nullable = false, length = 20)
    private StorageLocation storageLocation;

    @Column(name = "min_stock_qty", nullable = false, precision = 12, scale = 3)
    private BigDecimal minStockQty;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private LotStatus status;

    @Column(length = 255)
    private String memo;

    @Column(name = "expiry_source", length = 20)
    private String expirySource;
    @Column(name = "predicted_expiry_date")
    private LocalDate predictedExpiryDate;
    @Column(name = "expiry_model_version", length = 100)
    private String expiryModelVersion;
    @Column(name = "is_opened")
    private Boolean isOpened;
    @Column(name = "opened_date")
    private LocalDate openedDate;
    @Column(name = "stocked_on")
    private LocalDate stockedOn;
    @Enumerated(EnumType.STRING)
    @Column(name = "stock_in_source", nullable = false, length = 20)
    private StockInSource stockInSource = StockInSource.UNKNOWN;
    @Column(name = "condition_version", nullable = false)
    private long conditionVersion;
    @Column(name = "predicted_condition_version")
    private Long predictedConditionVersion;

    // 입고 조건을 추정하지 않고 명시된 값만 반영함.
    public void updateExpiryConditions(LocalDate stocked, Boolean opened, LocalDate openedOn, StockInSource source) {
        if (stocked != null && !java.util.Objects.equals(stockedOn, stocked)) {
            stockedOn = stocked; conditionVersion++;
        }
        if (opened != null && !java.util.Objects.equals(isOpened, opened)) {
            isOpened = opened; conditionVersion++;
            if (!opened) openedDate = null;
        }
        if (openedOn != null && !java.util.Objects.equals(openedDate, openedOn)) {
            openedDate = openedOn; conditionVersion++;
        }
        if (source != null && stockInSource != source) { stockInSource = source; conditionVersion++; }
    }

    // 사용자 기한을 덮어쓰지 않고 수락한 예측만 별도로 저장함.
    public void acceptExpiryPrediction(LocalDate date, String version) {
        validateActive();
        if (expiryDate != null) throw new BusinessException(ErrorCode.EXPIRY_CONFLICT);
        predictedExpiryDate = date;
        expiryModelVersion = version;
        predictedConditionVersion = conditionVersion;
        expirySource = "PREDICTED";
    }

    // 조건이 달라진 기존 예측의 재확인 필요 여부를 반환함.
    public boolean isExpiryReviewRequired() {
        return predictedExpiryDate != null && !java.util.Objects.equals(predictedConditionVersion, conditionVersion);
    }

    @Builder
    private InventoryLot(Long userId, String ingredientName, BigDecimal quantity, String unit,
                         LocalDate expiryDate, StorageLocation storageLocation, BigDecimal minStockQty, String memo) {
        this.userId = userId;
        this.ingredientName = ingredientName;
        this.quantity = quantity;
        this.unit = unit;
        this.expiryDate = expiryDate;
        this.expirySource = expiryDate == null ? null : "USER";
        this.storageLocation = storageLocation;
        this.minStockQty = minStockQty != null ? minStockQty : BigDecimal.ZERO;
        this.memo = memo;
        this.status = LotStatus.ACTIVE;
    }

    public void adjust(BigDecimal quantity, StorageLocation storageLocation, LocalDate expiryDate,
                       boolean clearExpiryDate, BigDecimal minStockQty, String memo) {
        validateActive();
        if (quantity != null) {
            validateQuantity(quantity, false);
            this.quantity = quantity;
            if (quantity.signum() == 0) {
                this.status = LotStatus.DEPLETED;
            }
        }
        if (storageLocation != null) {
            if (this.storageLocation != storageLocation) conditionVersion++;
            this.storageLocation = storageLocation;
        }
        if (clearExpiryDate || expiryDate != null) {
            this.expiryDate = clearExpiryDate ? null : expiryDate;
            this.expirySource = this.expiryDate == null ? null : "USER";
            this.predictedExpiryDate = null;
            this.predictedConditionVersion = null;
            this.expiryModelVersion = null;
            conditionVersion++;
        }
        if (minStockQty != null) {
            validateQuantity(minStockQty, false);
            this.minStockQty = minStockQty;
        }
        if (memo != null) {
            this.memo = memo;
        }
    }

    public void dispose(BigDecimal quantity) {
        validateActive();
        validateQuantity(quantity, true);
        if (quantity.compareTo(this.quantity) > 0) {
            throw new BusinessException(ErrorCode.INVENTORY_INVALID_QUANTITY,
                    "현재 재고보다 많은 수량을 폐기할 수 없습니다.");
        }
        this.quantity = this.quantity.subtract(quantity);
        if (this.quantity.signum() == 0) {
            this.status = LotStatus.DISPOSED;
        }
    }

    /** 조리 차감. 0이 되면 소진(DEPLETED). COOK_DEDUCT 이력은 조리 서비스가 같은 트랜잭션에서 남긴다. */
    public void deduct(BigDecimal quantity) {
        validateActive();
        validateQuantity(quantity, true);
        if (quantity.compareTo(this.quantity) > 0) {
            throw new BusinessException(ErrorCode.INVENTORY_INVALID_QUANTITY,
                    "현재 재고보다 많이 차감할 수 없습니다.");
        }
        this.quantity = this.quantity.subtract(quantity);
        if (this.quantity.signum() == 0) {
            this.status = LotStatus.DEPLETED;
        }
    }

    /** 조리 취소 복원. 차감했던 수량을 되돌리고, 소진된 묶음은 다시 사용 가능(ACTIVE) 상태로 바꾼다. */
    public void restore(BigDecimal quantity) {
        validateQuantity(quantity, true);
        BigDecimal restoredQuantity = this.quantity.add(quantity);
        validateQuantity(restoredQuantity, false);
        this.quantity = restoredQuantity;
        this.status = LotStatus.ACTIVE;
    }

    private void validateActive() {
        if (status != LotStatus.ACTIVE) {
            throw new BusinessException(ErrorCode.INVENTORY_INACTIVE_LOT);
        }
    }

    private static void validateQuantity(BigDecimal quantity, boolean positive) {
        if (quantity == null || quantity.signum() < 0 || (positive && quantity.signum() == 0)
                || quantity.stripTrailingZeros().scale() > 3
                || quantity.compareTo(new BigDecimal("999999999.999")) > 0) {
            throw new BusinessException(ErrorCode.INVENTORY_INVALID_QUANTITY);
        }
    }

    public ExpirationStatus expirationStatus(LocalDate today) {
        return ExpirationStatus.of(expiryDate, today);
    }
}
