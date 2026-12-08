-- PostgreSQL 버전 (H2 MODE=PostgreSQL 호환)
-- [운동기록] 운동별 수행 결과. 세션 기록(workout_logs) 1건에 계획한 운동마다 1행을 둔다.
-- 어떤 운동을 몇 세트 했는지 남겨 "일부 수행·건너뜀"이 무엇을 얼마나 뺀 것인지 알 수 있게 한다.
-- 운동 이름·계획 세트는 기록 시점 세션 계획의 사본이다 (나중에 세션이 바뀌어도 기록은 그대로).

CREATE TABLE workout_log_items (
    log_id        BIGINT        NOT NULL,
    sort_order    INT           NOT NULL,
    phase         VARCHAR(20)   NOT NULL,
    exercise_code VARCHAR(50)   NOT NULL,
    exercise_name VARCHAR(100)  NOT NULL,
    planned_sets  INT           NOT NULL,
    done_sets     INT           NOT NULL,

    PRIMARY KEY (log_id, sort_order),
    CONSTRAINT fk_workout_log_items_log FOREIGN KEY (log_id) REFERENCES workout_logs (id) ON DELETE CASCADE,
    CONSTRAINT ck_workout_log_items_planned_sets CHECK (planned_sets >= 1),
    CONSTRAINT ck_workout_log_items_done_sets CHECK (done_sets >= 0 AND done_sets <= planned_sets)
);
