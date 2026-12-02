-- Separate given/family names for display. Legacy rows keep NULL until the
-- user confirms them on profile edit; users.name stays the immutable username.
ALTER TABLE users
    ADD COLUMN first_name VARCHAR(120) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL
        AFTER name,
    ADD COLUMN last_name VARCHAR(120) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL
        AFTER first_name;
