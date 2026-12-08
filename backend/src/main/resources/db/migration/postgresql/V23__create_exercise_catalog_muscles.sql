-- PostgreSQL 버전 (H2 MODE=PostgreSQL 호환)
-- [운동근육] 운동별 자극 근육. 운동 화면의 앞·뒤 근육 그림에 색으로 표시한다 (참고용, 의학적 진단 아님).
-- role: PRIMARY(주로 쓰는 근육), SECONDARY(보조로 쓰는 근육). 운동마다 PRIMARY가 1개 이상 있다.
-- 데이터는 일반적인 운동 해부학 기준으로 팀이 작성했다. 작성 기준과 검수 상태는 docs/workout-exercise-muscles.md 참고.
-- load_areas(V10, 부상 제외용 관절)와는 다르다. 안전 판정에는 쓰지 않는다.

CREATE TABLE exercise_catalog_muscles (
    exercise_id BIGINT      NOT NULL,
    muscle      VARCHAR(20) NOT NULL,
    role        VARCHAR(10) NOT NULL,

    PRIMARY KEY (exercise_id, muscle),
    CONSTRAINT fk_exercise_catalog_muscles_exercise FOREIGN KEY (exercise_id) REFERENCES exercise_catalog (id) ON DELETE CASCADE,
    CONSTRAINT ck_exercise_catalog_muscles_muscle CHECK (muscle IN (
        'NECK', 'TRAPS', 'SHOULDERS', 'CHEST', 'BICEPS', 'TRICEPS', 'FOREARMS', 'ABS', 'OBLIQUES',
        'LATS', 'LOWER_BACK', 'GLUTES', 'QUADS', 'HAMSTRINGS', 'CALVES')),
    CONSTRAINT ck_exercise_catalog_muscles_role CHECK (role IN ('PRIMARY', 'SECONDARY'))
);

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'NECK', 'PRIMARY' FROM exercise_catalog WHERE code IN (
    'NECK_ROLL', 'NECK_STRETCH');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'TRAPS', 'PRIMARY' FROM exercise_catalog WHERE code IN (
    'FOAM_ROLL_BACK', 'Y_EXERCISE', 'BAND_PULL_APART');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'TRAPS', 'SECONDARY' FROM exercise_catalog WHERE code IN (
    'NECK_ROLL', 'NECK_STRETCH', 'SUPERMAN', 'DB_ROW', 'DB_LATERAL_RAISE', 'BAND_ROW', 'BB_DEADLIFT', 'BB_ROW',
    'BB_OHP');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'SHOULDERS', 'PRIMARY' FROM exercise_catalog WHERE code IN (
    'ARM_CIRCLE', 'JUMPING_JACK', 'Y_EXERCISE', 'MOUNTAIN_CLIMBER', 'DB_LATERAL_RAISE', 'BAND_PULL_APART',
    'BB_OHP');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'SHOULDERS', 'SECONDARY' FROM exercise_catalog WHERE code IN (
    'CHEST_STRETCH', 'WALL_PUSHUP', 'KNEE_PUSHUP', 'PUSHUP', 'BIRD_DOG', 'PLANK', 'BURPEE', 'DB_ROW',
    'DB_FLOOR_PRESS', 'BAND_CHEST_PRESS', 'KB_SWING', 'PULLUP');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'CHEST', 'PRIMARY' FROM exercise_catalog WHERE code IN (
    'CHEST_STRETCH', 'WALL_PUSHUP', 'KNEE_PUSHUP', 'PUSHUP', 'BURPEE', 'DB_FLOOR_PRESS', 'BAND_CHEST_PRESS');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'CHEST', 'SECONDARY' FROM exercise_catalog WHERE code IN (
    'MOUNTAIN_CLIMBER');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'BICEPS', 'PRIMARY' FROM exercise_catalog WHERE code IN (
    'DB_CURL', 'BB_CURL');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'BICEPS', 'SECONDARY' FROM exercise_catalog WHERE code IN (
    'DB_ROW', 'BAND_ROW', 'PULLUP', 'BB_ROW');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'TRICEPS', 'PRIMARY' FROM exercise_catalog WHERE code IN (
    'KNEE_PUSHUP', 'PUSHUP', 'DB_FLOOR_PRESS');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'TRICEPS', 'SECONDARY' FROM exercise_catalog WHERE code IN (
    'WALL_PUSHUP', 'BURPEE', 'BAND_CHEST_PRESS', 'BB_OHP');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'FOREARMS', 'PRIMARY' FROM exercise_catalog WHERE code IN (
    'WRIST_ANKLE_ROLL');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'FOREARMS', 'SECONDARY' FROM exercise_catalog WHERE code IN (
    'DB_RDL', 'DB_CURL', 'KB_DEADLIFT', 'PULLUP', 'HANGING_KNEE_RAISE', 'BB_DEADLIFT', 'BB_CURL');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'ABS', 'PRIMARY' FROM exercise_catalog WHERE code IN (
    'DEEP_BREATHING', 'BREATHING_RELAX', 'STANDING_KNEE_UP', 'DEAD_BUG', 'BIRD_DOG', 'PLANK', 'CRUNCH',
    'BICYCLE_CRUNCH', 'LYING_LEG_RAISE', 'SCISSOR_CROSS', 'MOUNTAIN_CLIMBER', 'HANGING_KNEE_RAISE');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'ABS', 'SECONDARY' FROM exercise_catalog WHERE code IN (
    'CAT_CAMEL', 'KNEE_PUSHUP', 'PUSHUP', 'STANDING_SIDE_CRUNCH', 'BURPEE', 'HIGH_KNEES', 'DB_GOBLET_SQUAT',
    'KB_SWING');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'OBLIQUES', 'PRIMARY' FROM exercise_catalog WHERE code IN (
    'HIP_CIRCLE', 'SUPINE_TWIST', 'BICYCLE_CRUNCH', 'STANDING_SIDE_CRUNCH');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'OBLIQUES', 'SECONDARY' FROM exercise_catalog WHERE code IN (
    'STANDING_KNEE_UP', 'DEAD_BUG', 'PLANK');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'LATS', 'PRIMARY' FROM exercise_catalog WHERE code IN (
    'CHILD_POSE', 'FOAM_ROLL_BACK', 'DB_ROW', 'BAND_ROW', 'PULLUP', 'BB_ROW');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'LATS', 'SECONDARY' FROM exercise_catalog WHERE code IN (
    'HANGING_KNEE_RAISE');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'LOWER_BACK', 'PRIMARY' FROM exercise_catalog WHERE code IN (
    'CAT_CAMEL', 'CHILD_POSE', 'SUPINE_TWIST', 'SUPERMAN', 'BIRD_DOG', 'BB_DEADLIFT');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'LOWER_BACK', 'SECONDARY' FROM exercise_catalog WHERE code IN (
    'HIP_CIRCLE', 'HAMSTRING_STRETCH', 'FOAM_ROLL_BACK', 'GLUTE_BRIDGE', 'Y_EXERCISE', 'DB_RDL', 'KB_SWING',
    'KB_DEADLIFT', 'BB_SQUAT', 'BB_ROW');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'GLUTES', 'PRIMARY' FROM exercise_catalog WHERE code IN (
    'HIP_CIRCLE', 'LEG_SWING', 'BW_SQUAT', 'CHAIR_SQUAT', 'GLUTE_BRIDGE', 'HIP_THRUST', 'FORWARD_LUNGE',
    'BACKWARD_LUNGE', 'JUMP_SQUAT', 'DB_GOBLET_SQUAT', 'DB_RDL', 'KB_SWING', 'KB_DEADLIFT', 'BB_SQUAT',
    'BB_DEADLIFT', 'BB_LUNGE');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'GLUTES', 'SECONDARY' FROM exercise_catalog WHERE code IN (
    'MARCH_IN_PLACE', 'JUMPING_JACK', 'CHILD_POSE', 'SUPINE_TWIST', 'SUPERMAN', 'BIRD_DOG', 'BURPEE', 'HIGH_KNEES',
    'MARCH_BRISK');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'QUADS', 'PRIMARY' FROM exercise_catalog WHERE code IN (
    'MARCH_IN_PLACE', 'QUAD_STRETCH', 'BW_SQUAT', 'CHAIR_SQUAT', 'FORWARD_LUNGE', 'BACKWARD_LUNGE', 'JUMP_SQUAT',
    'BURPEE', 'HIGH_KNEES', 'MARCH_BRISK', 'DB_GOBLET_SQUAT', 'BB_SQUAT', 'BB_LUNGE');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'QUADS', 'SECONDARY' FROM exercise_catalog WHERE code IN (
    'LEG_SWING', 'JUMPING_JACK', 'HIP_THRUST', 'STANDING_KNEE_UP', 'LYING_LEG_RAISE', 'SCISSOR_CROSS',
    'MOUNTAIN_CLIMBER', 'KB_DEADLIFT', 'BB_DEADLIFT');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'HAMSTRINGS', 'PRIMARY' FROM exercise_catalog WHERE code IN (
    'LEG_SWING', 'HAMSTRING_STRETCH', 'DB_RDL', 'KB_SWING', 'KB_DEADLIFT', 'BB_DEADLIFT');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'HAMSTRINGS', 'SECONDARY' FROM exercise_catalog WHERE code IN (
    'CALF_STRETCH', 'BW_SQUAT', 'CHAIR_SQUAT', 'GLUTE_BRIDGE', 'HIP_THRUST', 'FORWARD_LUNGE', 'BACKWARD_LUNGE',
    'JUMP_SQUAT', 'DB_GOBLET_SQUAT', 'BB_SQUAT', 'BB_LUNGE');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'CALVES', 'PRIMARY' FROM exercise_catalog WHERE code IN (
    'WRIST_ANKLE_ROLL', 'MARCH_IN_PLACE', 'JUMPING_JACK', 'CALF_STRETCH', 'JUMP_SQUAT', 'CALF_RAISE', 'HIGH_KNEES',
    'MARCH_BRISK');

INSERT INTO exercise_catalog_muscles (exercise_id, muscle, role)
SELECT id, 'CALVES', 'SECONDARY' FROM exercise_catalog WHERE code IN (
    'HAMSTRING_STRETCH', 'BW_SQUAT', 'FORWARD_LUNGE', 'BURPEE');
