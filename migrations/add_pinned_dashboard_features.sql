-- Migration: Add pinned dashboard features
-- Date: 2025-01-17
-- Description: Adds tables for user dashboard preferences, dashboard sharing, and user preferences

-- User Dashboard Preferences Table
CREATE TABLE IF NOT EXISTS user_dashboard_preference (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
    dashboard_id INTEGER NOT NULL REFERENCES dashboard(id) ON DELETE CASCADE,
    is_pinned BOOLEAN DEFAULT FALSE,
    pinned_at TIMESTAMP WITH TIME ZONE,
    display_order INTEGER,
    color VARCHAR(7), -- Hex color code
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),

    -- Constraints
    UNIQUE(user_id, dashboard_id),
    CHECK (color IS NULL OR color ~ '^#[0-9A-Fa-f]{6}$') -- Validate hex color format
);

-- User Preferences Table
CREATE TABLE IF NOT EXISTS user_preferences (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL UNIQUE REFERENCES "user"(id) ON DELETE CASCADE,
    default_sort VARCHAR(20) DEFAULT 'CREATED_DATE' CHECK (default_sort IN ('MANUAL', 'CREATED_DATE', 'UPDATED_DATE', 'NAME', 'OWNER')),
    default_view VARCHAR(10) DEFAULT 'GRID' CHECK (default_view IN ('GRID', 'LIST')),
    show_thumbnails BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Dashboard Share Table
CREATE TABLE IF NOT EXISTS dashboard_share (
    id SERIAL PRIMARY KEY,
    dashboard_id INTEGER NOT NULL REFERENCES dashboard(id) ON DELETE CASCADE,
    share_token VARCHAR(255) NOT NULL UNIQUE,
    created_by INTEGER NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
    expires_at TIMESTAMP WITH TIME ZONE,
    is_active BOOLEAN DEFAULT TRUE,
    access_count INTEGER DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_user_dashboard_preference_user_id ON user_dashboard_preference(user_id);
CREATE INDEX IF NOT EXISTS idx_user_dashboard_preference_dashboard_id ON user_dashboard_preference(dashboard_id);
CREATE INDEX IF NOT EXISTS idx_user_dashboard_preference_pinned ON user_dashboard_preference(user_id, is_pinned, pinned_at) WHERE is_pinned = TRUE;

CREATE INDEX IF NOT EXISTS idx_user_preferences_user_id ON user_preferences(user_id);

CREATE INDEX IF NOT EXISTS idx_dashboard_share_token ON dashboard_share(share_token);
CREATE INDEX IF NOT EXISTS idx_dashboard_share_dashboard_id ON dashboard_share(dashboard_id);
CREATE INDEX IF NOT EXISTS idx_dashboard_share_expires_at ON dashboard_share(expires_at) WHERE expires_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_dashboard_share_active ON dashboard_share(dashboard_id, is_active) WHERE is_active = TRUE;

-- Triggers for updated_at timestamps
CREATE OR REPLACE FUNCTION update_updated_at_column()
    RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE 'plpgsql';

CREATE OR REPLACE TRIGGER update_user_dashboard_preference_updated_at
    BEFORE UPDATE ON user_dashboard_preference
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

CREATE OR REPLACE TRIGGER update_user_preferences_updated_at
    BEFORE UPDATE ON user_preferences
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

CREATE OR REPLACE TRIGGER update_dashboard_share_updated_at
    BEFORE UPDATE ON dashboard_share
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Add comments for documentation
COMMENT ON TABLE user_dashboard_preference IS 'Stores user-specific preferences for dashboards including pinning and display order';
COMMENT ON TABLE user_preferences IS 'Stores global user preferences for dashboard display';
COMMENT ON TABLE dashboard_share IS 'Stores shareable links for dashboards';

COMMENT ON COLUMN user_dashboard_preference.is_pinned IS 'Whether the dashboard is pinned by the user';
COMMENT ON COLUMN user_dashboard_preference.pinned_at IS 'When the dashboard was pinned';
COMMENT ON COLUMN user_dashboard_preference.display_order IS 'Manual ordering position for dashboards';
COMMENT ON COLUMN user_dashboard_preference.color IS 'Custom color for dashboard card (hex format)';

COMMENT ON COLUMN user_preferences.default_sort IS 'Default sorting option for dashboards';
COMMENT ON COLUMN user_preferences.default_view IS 'Default view mode (grid or list)';
COMMENT ON COLUMN user_preferences.show_thumbnails IS 'Whether to show thumbnail images';

COMMENT ON COLUMN dashboard_share.share_token IS 'Unique token for sharing the dashboard';
COMMENT ON COLUMN dashboard_share.expires_at IS 'When the share expires (NULL for no expiration)';
COMMENT ON COLUMN dashboard_share.is_active IS 'Whether the share is currently active';
COMMENT ON COLUMN dashboard_share.access_count IS 'Number of times the share has been accessed';