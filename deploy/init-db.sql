-- Database initialization script for PostgreSQL
-- This script creates the initial database schema and sets up proper permissions
CREATE INDEX IF NOT EXISTS idx_scripts_created_at ON scripts(created_at);
CREATE INDEX IF NOT EXISTS idx_scripts_updated_at ON scripts(updated_at);
CREATE INDEX IF NOT EXISTS idx_script_runs_created_at ON script_runs(created_at);
CREATE INDEX IF NOT EXISTS idx_script_runs_status ON script_runs(status);
CREATE INDEX IF NOT EXISTS idx_script_runs_script_id ON script_runs(script_id);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_api_keys_key ON api_keys(key);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created_at ON audit_logs(created_at);
CREATE INDEX IF NOT EXISTS idx_audit_logs_user_id ON audit_logs(user_id);

-- Create database user for read-only operations (for monitoring)
CREATE USER IF NOT EXISTS scripts_readonly WITH PASSWORD 'readonly_password';
GRANT CONNECT ON DATABASE scripts TO scripts_readonly;
GRANT USAGE ON SCHEMA public TO scripts_readonly;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO scripts_readonly;
GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO scripts_readonly;

-- Set default privileges for future tables
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO scripts_readonly;

-- Create database configuration table for runtime settings
CREATE TABLE IF NOT EXISTS system_config (
    id SERIAL PRIMARY KEY,
    key VARCHAR(255) UNIQUE NOT NULL,
    value TEXT,
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Insert default configuration
INSERT INTO system_config (key, value, description) VALUES
('max_concurrent_scripts', '10', 'Maximum number of scripts that can run concurrently'),
('default_script_timeout', '300', 'Default timeout for script execution in seconds'),
('log_retention_days', '90', 'Number of days to retain execution logs'),
('enable_audit_logging', 'true', 'Enable audit logging for all operations'),
('max_script_size', '10485760', 'Maximum script size in bytes (10MB)')
ON CONFLICT (key) DO NOTHING;

-- Create stored procedures for maintenance
CREATE OR REPLACE FUNCTION cleanup_old_runs(retention_days INTEGER DEFAULT 90)
RETURNS INTEGER AS $$
DECLARE
    deleted_count INTEGER;
BEGIN
    DELETE FROM script_runs 
    WHERE created_at < CURRENT_TIMESTAMP - INTERVAL '1 day' * retention_days;
    
    GET DIAGNOSTICS deleted_count = ROW_COUNT;
    
    INSERT INTO audit_logs (action, details) 
    VALUES ('cleanup', CONCAT('Deleted ', deleted_count, ' old script runs'));
    
    RETURN deleted_count;
END;
$$ LANGUAGE plpgsql;

-- Create function to get database statistics
CREATE OR REPLACE FUNCTION get_database_stats()
RETURNS JSON AS $$
DECLARE
    result JSON;
BEGIN
    SELECT json_build_object(
        'total_scripts', (SELECT COUNT(*) FROM scripts),
        'total_runs', (SELECT COUNT(*) FROM script_runs),
        'active_runs', (SELECT COUNT(*) FROM script_runs WHERE status = 'running'),
        'failed_runs', (SELECT COUNT(*) FROM script_runs WHERE status = 'failed'),
        'total_users', (SELECT COUNT(*) FROM users),
        'database_size', pg_size_pretty(pg_database_size('scripts')),
        'last_cleanup', (SELECT MAX(created_at) FROM audit_logs WHERE action = 'cleanup')
    ) INTO result;
    
    RETURN result;
END;
$$ LANGUAGE plpgsql;

-- Grant execute permissions to readonly user
GRANT EXECUTE ON FUNCTION get_database_stats() TO scripts_readonly;

-- Create trigger for updating updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Create triggers for tables with updated_at columns
CREATE TRIGGER update_scripts_updated_at 
    BEFORE UPDATE ON scripts 
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_users_updated_at 
    BEFORE UPDATE ON users 
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_api_keys_updated_at 
    BEFORE UPDATE ON api_keys 
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Create view for monitoring dashboard
CREATE OR REPLACE VIEW monitoring_stats AS
SELECT 
    'scripts' as metric_type,
    COUNT(*) as total_count,
    COUNT(CASE WHEN created_at > CURRENT_TIMESTAMP - INTERVAL '24 hours' THEN 1 END) as last_24h_count,
    COUNT(CASE WHEN created_at > CURRENT_TIMESTAMP - INTERVAL '7 days' THEN 1 END) as last_7d_count
FROM scripts
UNION ALL
SELECT 
    'runs' as metric_type,
    COUNT(*) as total_count,
    COUNT(CASE WHEN created_at > CURRENT_TIMESTAMP - INTERVAL '24 hours' THEN 1 END) as last_24h_count,
    COUNT(CASE WHEN created_at > CURRENT_TIMESTAMP - INTERVAL '7 days' THEN 1 END) as last_7d_count
FROM script_runs
UNION ALL
SELECT 
    'users' as metric_type,
    COUNT(*) as total_count,
    COUNT(CASE WHEN created_at > CURRENT_TIMESTAMP - INTERVAL '24 hours' THEN 1 END) as last_24h_count,
    COUNT(CASE WHEN created_at > CURRENT_TIMESTAMP - INTERVAL '7 days' THEN 1 END) as last_7d_count
FROM users;

-- Grant access to monitoring view
GRANT SELECT ON monitoring_stats TO scripts_readonly;
