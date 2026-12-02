-- ==========================================================================
-- WEALTHBRIDGE — PostgreSQL-Compatible Stored Function Stubs
-- Auto-converted from stored_procedures_contributions.sql (MySQL → PostgreSQL)
-- Purpose: Register function signatures so callproc() doesn't raise NameError.
-- Note:    process_monthly_contribution is NOT called from any API endpoint.
--          All contribution tripartite logic is handled in wbmf_db.py Python code.
--          These are stub implementations for schema completeness only.
-- Official Contact: wealthbridge.coopsociety@gmail.com
-- ==========================================================================

-- 1. process_monthly_contribution
CREATE OR REPLACE FUNCTION process_monthly_contribution(
    p_member_id          INT,
    p_total_amount       NUMERIC(15,2),
    p_payment_method     VARCHAR(50),
    p_channel_ref        VARCHAR(100),
    p_verified_by_officer_id INT,
    INOUT p_status       VARCHAR(20)  DEFAULT '',
    INOUT p_message      VARCHAR(255) DEFAULT ''
)
RETURNS RECORD
LANGUAGE plpgsql
AS $$
BEGIN
    -- Stub: logic is implemented in Python wbmf_db.py
    p_status  := 'STUB';
    p_message := 'Handled by application layer';
END;
$$;

-- 2. get_member_consolidated_statement
CREATE OR REPLACE FUNCTION get_member_consolidated_statement(
    p_member_id INT
)
RETURNS VOID
LANGUAGE plpgsql
AS $$
BEGIN
    -- Stub: implemented in Python wbmf_db.py
    RETURN;
END;
$$;

-- 3. process_new_member_onboarding
CREATE OR REPLACE FUNCTION process_new_member_onboarding(
    p_member_id INT
)
RETURNS VOID
LANGUAGE plpgsql
AS $$
BEGIN
    -- Stub: implemented in Python wbmf_db.py
    RETURN;
END;
$$;

-- 4. MySQL DATEDIFF compatibility for legacy queries
CREATE OR REPLACE FUNCTION datediff(d1 date, d2 date)
RETURNS integer
LANGUAGE sql
IMMUTABLE
AS $$
    SELECT (d1 - d2);
$$;

CREATE OR REPLACE FUNCTION datediff(d1 timestamptz, d2 timestamptz)
RETURNS integer
LANGUAGE sql
IMMUTABLE
AS $$
    SELECT (d1::date - d2::date);
$$;
