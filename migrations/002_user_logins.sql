-- User login and account status tracking for Admin Dashboard

CREATE TABLE IF NOT EXISTS user_accounts (
    owner_email TEXT PRIMARY KEY,
    display_name TEXT,
    account_status TEXT NOT NULL DEFAULT 'active', -- active, suspended
    first_login_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_login_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    login_count BIGINT NOT NULL DEFAULT 1,
    last_login_source TEXT NOT NULL DEFAULT 'streamlit'
);

CREATE INDEX IF NOT EXISTS idx_user_accounts_last_login
ON user_accounts (last_login_at DESC);

CREATE INDEX IF NOT EXISTS idx_user_accounts_status
ON user_accounts (account_status);
