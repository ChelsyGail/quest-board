-- Optional organizer-provided text explaining how a claimed reward is collected.
-- NULL means instructions were not provided; clients must not invent fulfilment details.
ALTER TABLE rewards
    ADD COLUMN collection_instructions TEXT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL
        AFTER description;
