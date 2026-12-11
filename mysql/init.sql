USE random_data;

CREATE TABLE IF NOT EXISTS random_number (
    sample_id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
    source VARCHAR(64) NOT NULL,
    random_value INT NOT NULL,
    measured_at DATETIME(6) NOT NULL COMMENT 'Measurement time in UTC',
    received_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    mqtt_topic VARCHAR(255) NOT NULL,
    INDEX source_time (source, measured_at),
    CONSTRAINT random_value_range CHECK (random_value BETWEEN 1 AND 100)
);
