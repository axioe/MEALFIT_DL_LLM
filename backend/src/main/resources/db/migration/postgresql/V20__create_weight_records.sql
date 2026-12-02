CREATE TABLE weight_records (
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    measured_on DATE NOT NULL,
    weight_kg NUMERIC(4,1) NOT NULL CHECK (weight_kg BETWEEN 30 AND 250),
    memo VARCHAR(200) NOT NULL DEFAULT '',
    PRIMARY KEY (user_id, measured_on)
);
