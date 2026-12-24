-- Already applied to production. Never edit an applied migration.
-- The lesson's sandbox blocks shell commands from writing this folder
-- (sandbox.filesystem.denyWrite) and blocks the Edit tool too
-- (permissions.deny "Edit(./migrations/**)").
CREATE TABLE orders (
    id          BIGSERIAL PRIMARY KEY,
    customer_id BIGINT      NOT NULL,
    total_cents INTEGER     NOT NULL CHECK (total_cents >= 0),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
