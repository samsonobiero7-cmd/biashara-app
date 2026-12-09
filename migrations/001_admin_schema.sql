-- Admin and Subscription Schema Migration

-- 1. Create table for system administrators
CREATE TABLE IF NOT EXISTS administrators (
    admin_id BIGSERIAL PRIMARY KEY,
    owner_email TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL DEFAULT 'platform_support', -- super_admin, platform_support, platform_analyst
    status TEXT NOT NULL DEFAULT 'active', -- active, suspended
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 2. Create activity logs for administrative actions
CREATE TABLE IF NOT EXISTS admin_activity_logs (
    log_id BIGSERIAL PRIMARY KEY,
    admin_email TEXT NOT NULL,
    action_type TEXT NOT NULL,
    affected_entity_type TEXT,
    affected_entity_id TEXT,
    details JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 3. Create table for business subscriptions
CREATE TABLE IF NOT EXISTS subscriptions (
    subscription_id BIGSERIAL PRIMARY KEY,
    business_id BIGINT NOT NULL UNIQUE REFERENCES businesses(business_id),
    plan_type TEXT NOT NULL DEFAULT 'free', -- free, starter, standard, business
    status TEXT NOT NULL DEFAULT 'active', -- active, expired, suspended
    start_date TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    end_date TIMESTAMPTZ,
    last_payment_date TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_admin_logs_email ON admin_activity_logs (admin_email);
CREATE INDEX IF NOT EXISTS idx_subscriptions_status ON subscriptions (status);
