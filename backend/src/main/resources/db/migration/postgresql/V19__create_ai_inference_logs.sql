CREATE TABLE ai_inference_logs (
    id UUID PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    usage_date DATE NOT NULL,
    operation VARCHAR(20) NOT NULL,
    outcome VARCHAR(20) NOT NULL,
    started_at TIMESTAMP(6) NOT NULL,
    finished_at TIMESTAMP(6)
);
CREATE INDEX idx_ai_inference_user_date ON ai_inference_logs(user_id, usage_date);
