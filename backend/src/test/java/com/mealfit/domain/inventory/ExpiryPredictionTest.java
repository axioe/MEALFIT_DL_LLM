package com.mealfit.domain.inventory;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.mealfit.domain.inventory.entity.*;
import com.mealfit.domain.inventory.service.*;
import com.mealfit.global.exception.BusinessException;
import java.math.BigDecimal;
import java.time.*;
import org.junit.jupiter.api.Test;
import static org.assertj.core.api.Assertions.*;

class ExpiryPredictionTest {
    private final Clock clock=Clock.fixed(Instant.parse("2026-12-02T03:00:00Z"),ZoneOffset.UTC);
    private final ObjectMapper json=new ObjectMapper().findAndRegisterModules();
    private final ExpiryProposalTokens tokens=new ExpiryProposalTokens(json,"test-only-32-characters-key-for-expiry",clock);

    // 기존 사용자 기한을 예측 수락으로 덮어쓰지 못하게 함.
    @Test void userExpiryWins() {
        var lot=lot(LocalDate.of(2026,12,10));
        assertThatThrownBy(()->lot.acceptExpiryPrediction(LocalDate.of(2026,12,5),"v1")).isInstanceOf(BusinessException.class);
        assertThat(lot.getExpirySource()).isEqualTo("USER");
    }

    // 예측 경과 재고는 사용자 기한 상태 계산에서 제외하지 않음.
    @Test void predictedExpiryDoesNotExcludeStock() {
        var lot=lot(null);
        lot.updateExpiryConditions(LocalDate.of(2026,11,20),false,null,StockInSource.DIRECT);
        lot.acceptExpiryPrediction(LocalDate.of(2026,11,25),"v1");
        assertThat(lot.expirationStatus(LocalDate.of(2026,12,2))).isEqualTo(ExpirationStatus.UNKNOWN);
        assertThat(lot.getExpiryDate()).isNull();
        lot.adjust(null,StorageLocation.FREEZER,null,false,null,null);
        assertThat(lot.isExpiryReviewRequired()).isTrue();
        assertThat(lot.getStockedOn()).isEqualTo(LocalDate.of(2026,11,20));
    }

    // 서명 위조와 만료 제안을 저장 전에 거부함.
    @Test void signedProposalRejectsTamperAndExpiry() {
        var p=new ExpiryProposalTokens.Proposal("id",1L,2L,"conditions",0,LocalDate.of(2026,12,5),"v1","r1",3,5,"{}",
            LocalDate.of(2026,12,2),clock.instant().getEpochSecond()+300);
        String token=tokens.issue(p);
        assertThat(tokens.verify(token)).isEqualTo(p);
        assertThatThrownBy(()->tokens.verify(token+"tampered")).isInstanceOf(BusinessException.class);
        var later=new ExpiryProposalTokens(json,"test-only-32-characters-key-for-expiry",Clock.offset(clock,Duration.ofSeconds(300)));
        assertThatThrownBy(()->later.verify(token)).isInstanceOf(BusinessException.class);
    }

    // 자정 경계에서 이전 기준일 제안은 만료 시간 이전이어도 거부함.
    @Test void midnightInvalidatesProposal() {
        var p=new ExpiryProposalTokens.Proposal("id",1L,2L,"conditions",0,LocalDate.of(2026,12,5),"v1","r1",3,5,"{}",
            LocalDate.of(2026,12,1),clock.instant().getEpochSecond()+30);
        assertThatThrownBy(()->tokens.verify(tokens.issue(p))).isInstanceOf(BusinessException.class);
    }

    // 개봉일과 입고일의 역전을 차단함.
    @Test void conditionDateValidation() {
        assertThatThrownBy(()->ExpiryPredictionService.validateConditions(LocalDate.of(2026,12,2),true,
            LocalDate.of(2026,12,1),LocalDate.of(2026,12,2))).isInstanceOf(BusinessException.class);
    }

    // 날짜 경계 상태를 서버 기준일로 계산함.
    @Test void expirationBoundaries() {
        LocalDate today=LocalDate.of(2026,12,2);
        assertThat(ExpirationStatus.of(today.minusDays(1),today)).isEqualTo(ExpirationStatus.EXPIRED);
        assertThat(ExpirationStatus.of(today,today)).isEqualTo(ExpirationStatus.TODAY);
        assertThat(ExpirationStatus.of(today.plusDays(3),today)).isEqualTo(ExpirationStatus.IMMINENT);
        assertThat(ExpirationStatus.of(today.plusDays(4),today)).isEqualTo(ExpirationStatus.NORMAL);
    }

    // 외부 데이터와 무관한 단위 테스트용 로트를 구성함.
    private InventoryLot lot(LocalDate expiry) {
        return InventoryLot.builder().userId(1L).ingredientName("우유").quantity(BigDecimal.ONE)
            .unit("L").storageLocation(StorageLocation.FRIDGE).expiryDate(expiry).build();
    }
}
