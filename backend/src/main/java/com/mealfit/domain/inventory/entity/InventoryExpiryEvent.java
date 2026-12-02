package com.mealfit.domain.inventory.entity;
import jakarta.persistence.*;
import java.time.LocalDateTime;
import lombok.*;

@Entity @Table(name = "inventory_expiry_events") @Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class InventoryExpiryEvent {
    @Id @GeneratedValue(strategy = GenerationType.IDENTITY) private Long id;
    @Column(name="user_id", nullable=false) private Long userId;
    @Column(name="lot_id", nullable=false) private Long lotId;
    @Column(name="event_type", nullable=false, length=30) private String eventType;
    @Column(name="proposal_id", length=36) private String proposalId;
    @Column(name="before_state", nullable=false, columnDefinition="TEXT") private String beforeState;
    @Column(name="after_state", nullable=false, columnDefinition="TEXT") private String afterState;
    @Column(name="created_at", nullable=false) private LocalDateTime createdAt;

    // 조건 변경과 예측 수락의 전후 상태를 기록함.
    public InventoryExpiryEvent(Long user, Long lot, String type, String proposal, String before, String after) {
        userId=user; lotId=lot; eventType=type; proposalId=proposal; beforeState=before; afterState=after;
        createdAt=LocalDateTime.now(java.time.ZoneId.of("Asia/Seoul"));
    }
}
