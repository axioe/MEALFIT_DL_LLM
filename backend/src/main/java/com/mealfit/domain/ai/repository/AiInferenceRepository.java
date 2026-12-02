package com.mealfit.domain.ai.repository;

import java.time.LocalDateTime;
import java.util.UUID;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

@Repository
@RequiredArgsConstructor
public class AiInferenceRepository {
    private final JdbcTemplate jdbc;

    public boolean reserve(UUID id, Long userId, String operation, LocalDateTime now, Integer limit) {
        if (limit != null) {
            long count = jdbc.queryForObject("select count(*) from ai_inference_logs where user_id = ? and usage_date = ?",
                    Long.class, userId, now.toLocalDate());
            if (count >= limit) return false;
        }
        jdbc.update("""
                insert into ai_inference_logs (id, user_id, usage_date, operation, outcome, started_at)
                values (?, ?, ?, ?, 'STARTED', ?)
                """, id, userId, now.toLocalDate(), operation, now);
        return true;
    }

    public void finish(UUID id, String outcome, LocalDateTime now) {
        jdbc.update("update ai_inference_logs set outcome = ?, finished_at = ? where id = ?", outcome, now, id);
    }
}
