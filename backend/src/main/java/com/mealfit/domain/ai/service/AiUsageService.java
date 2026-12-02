package com.mealfit.domain.ai.service;

import com.mealfit.domain.ai.repository.AiInferenceRepository;
import com.mealfit.domain.user.repository.UserRepository;
import com.mealfit.global.exception.BusinessException;
import com.mealfit.global.exception.ErrorCode;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class AiUsageService {
    private static final ZoneId SEOUL = ZoneId.of("Asia/Seoul");
    private final AiInferenceRepository logs;
    private final UserRepository users;
    private final Integer dailyLimit;

    public AiUsageService(AiInferenceRepository logs, UserRepository users,
                          @Value("${mealfit.ai.daily-generation-limit:}") Integer dailyLimit) {
        if (dailyLimit != null && dailyLimit < 0) throw new IllegalArgumentException("AI 일일 한도는 0 이상이어야 합니다.");
        this.logs = logs;
        this.users = users;
        this.dailyLimit = dailyLimit;
    }

    // 회원 행은 횟수 조회와 호출 예약 사이에서만 잠근다. 외부 호출은 이 트랜잭션 밖에서 실행된다.
    @Transactional
    public UUID reserve(Long userId, String operation) {
        users.findByIdForUpdate(userId).filter(user -> user.getDeletedAt() == null)
                .orElseThrow(() -> new BusinessException(ErrorCode.UNAUTHORIZED));
        UUID id = UUID.randomUUID();
        if (!logs.reserve(id, userId, operation, LocalDateTime.now(SEOUL), dailyLimit)) {
            throw new BusinessException(ErrorCode.AI_DAILY_LIMIT);
        }
        return id;
    }

    @Transactional
    public void finish(UUID id, boolean accepted) {
        logs.finish(id, accepted ? "ACCEPTED" : "FAILED", LocalDateTime.now(SEOUL));
    }
}
