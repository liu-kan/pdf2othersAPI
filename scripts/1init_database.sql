-- =============================================
-- PDF2OTHERS API 数据库初始化脚本
-- =============================================

-- 启用UUID扩展
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- =============================================
-- 1. 文件记录表 (现有)
-- =============================================
CREATE TABLE IF NOT EXISTS file_records (
    id SERIAL PRIMARY KEY,
    blake3_hash VARCHAR(64) NOT NULL,
    sha256_hash VARCHAR(64) NOT NULL,
    file_size_kb INTEGER NOT NULL,
    original_filename VARCHAR(255),
    collision_id INTEGER NOT NULL DEFAULT 0,
    is_processed BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- =============================================
-- 2. 处理任务表 (现有)
-- =============================================
DO $$ 
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'job_type') THEN
        CREATE TYPE job_type AS ENUM ('pdf_to_md', 'md_to_txt', 'full_conversion');
    END IF;
END $$;

DO $$ 
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'job_status') THEN
        CREATE TYPE job_status AS ENUM ('pending', 'in_progress', 'completed', 'failed', 'cancelled');
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS processing_jobs (
    id SERIAL PRIMARY KEY,
    file_record_id INTEGER NOT NULL REFERENCES file_records(id) ON DELETE CASCADE,
    job_type job_type NOT NULL,
    status job_status NOT NULL DEFAULT 'pending',
    started_at TIMESTAMP WITH TIME ZONE,
    completed_at TIMESTAMP WITH TIME ZONE,
    error_message TEXT,
    metadata JSONB,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- =============================================
-- 3. API密钥表 (新增)
-- =============================================
CREATE TABLE IF NOT EXISTS api_keys (
    id VARCHAR(36) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    key_hash VARCHAR(128) NOT NULL UNIQUE,
    description TEXT,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP WITH TIME ZONE,
    last_used_at TIMESTAMP WITH TIME ZONE,
    usage_count INTEGER NOT NULL DEFAULT 0,
    rate_limit_per_hour INTEGER,
    permissions TEXT
);

-- =============================================
-- 4. API密钥使用日志表 (新增)
-- =============================================
CREATE TABLE IF NOT EXISTS api_key_usage_logs (
    id BIGSERIAL PRIMARY KEY,
    api_key_id VARCHAR(36) NOT NULL REFERENCES api_keys(id) ON DELETE CASCADE,
    endpoint VARCHAR(200) NOT NULL,
    method VARCHAR(10) NOT NULL,
    client_ip VARCHAR(45) NOT NULL,
    accessed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    response_status INTEGER NOT NULL,
    response_time_ms REAL NOT NULL
);

-- =============================================
-- 创建索引
-- =============================================

-- 文件记录表索引
CREATE INDEX IF NOT EXISTS idx_file_records_blake3_hash ON file_records(blake3_hash);
CREATE INDEX IF NOT EXISTS idx_file_records_blake3_collision ON file_records(blake3_hash, collision_id);
CREATE INDEX IF NOT EXISTS idx_file_records_blake3_sha256_size ON file_records(blake3_hash, sha256_hash, file_size_kb);
CREATE INDEX IF NOT EXISTS idx_file_records_created_at ON file_records(created_at);
CREATE INDEX IF NOT EXISTS idx_file_records_is_processed ON file_records(is_processed);

-- 处理任务表索引
CREATE INDEX IF NOT EXISTS idx_processing_jobs_file_record_id ON processing_jobs(file_record_id);
CREATE INDEX IF NOT EXISTS idx_processing_jobs_status ON processing_jobs(status);
CREATE INDEX IF NOT EXISTS idx_processing_jobs_job_type ON processing_jobs(job_type);
CREATE INDEX IF NOT EXISTS idx_processing_jobs_created_at ON processing_jobs(created_at);

-- API密钥表索引
CREATE INDEX IF NOT EXISTS idx_api_keys_key_hash ON api_keys(key_hash);
CREATE INDEX IF NOT EXISTS idx_api_keys_is_active ON api_keys(is_active);
CREATE INDEX IF NOT EXISTS idx_api_keys_expires_at ON api_keys(expires_at);
CREATE INDEX IF NOT EXISTS idx_api_keys_name ON api_keys(name);
CREATE INDEX IF NOT EXISTS idx_api_keys_name_active ON api_keys(name, is_active);
CREATE INDEX IF NOT EXISTS idx_api_keys_expires_active ON api_keys(expires_at, is_active);

-- API密钥使用日志表索引
CREATE INDEX IF NOT EXISTS idx_api_key_usage_logs_api_key_id ON api_key_usage_logs(api_key_id);
CREATE INDEX IF NOT EXISTS idx_api_key_usage_logs_accessed_at ON api_key_usage_logs(accessed_at);
CREATE INDEX IF NOT EXISTS idx_api_key_usage_logs_endpoint ON api_key_usage_logs(endpoint);
CREATE INDEX IF NOT EXISTS idx_api_key_usage_logs_client_ip ON api_key_usage_logs(client_ip);
CREATE INDEX IF NOT EXISTS idx_usage_logs_api_key_time ON api_key_usage_logs(api_key_id, accessed_at);
CREATE INDEX IF NOT EXISTS idx_usage_logs_endpoint_time ON api_key_usage_logs(endpoint, accessed_at);
CREATE INDEX IF NOT EXISTS idx_usage_logs_ip_time ON api_key_usage_logs(client_ip, accessed_at);

-- =============================================
-- 创建触发器函数
-- =============================================

-- 更新时间戳触发器函数
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

-- =============================================
-- 创建触发器
-- =============================================

-- 文件记录表触发器
DROP TRIGGER IF EXISTS update_file_records_updated_at ON file_records;
CREATE TRIGGER update_file_records_updated_at 
    BEFORE UPDATE ON file_records 
    FOR EACH ROW 
    EXECUTE FUNCTION update_updated_at_column();

-- 处理任务表触发器
DROP TRIGGER IF EXISTS update_processing_jobs_updated_at ON processing_jobs;
CREATE TRIGGER update_processing_jobs_updated_at 
    BEFORE UPDATE ON processing_jobs 
    FOR EACH ROW 
    EXECUTE FUNCTION update_updated_at_column();

-- API密钥表触发器
DROP TRIGGER IF EXISTS update_api_keys_updated_at ON api_keys;
CREATE TRIGGER update_api_keys_updated_at 
    BEFORE UPDATE ON api_keys 
    FOR EACH ROW 
    EXECUTE FUNCTION update_updated_at_column();

-- =============================================
-- 插入初始数据 (示例密钥)
-- =============================================

-- 注意: 以下密钥仅用于演示，生产环境必须更改

-- 插入默认管理员API密钥
-- 密钥明文: pdf2others-admin-2024-demo
INSERT INTO api_keys (id, name, key_hash, description, permissions) 
VALUES (
    'admin-2024-001-demo-uuid-key1234567',
    'admin-default',
    '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewUb9m8Q6tJv6nI6',
    'Default admin API key - MUST change in production environment',
    '["admin:*"]'
) ON CONFLICT (key_hash) DO NOTHING;

-- 插入默认转换API密钥
-- 密钥明文: pdf2others-convert-2024-demo
INSERT INTO api_keys (id, name, key_hash, description, permissions, rate_limit_per_hour)
VALUES (
    'convert-2024-002-demo-uuid-key123456',
    'converter-default',
    '$2b$12$8H.xZJ9k3bP9mX2QfO7ZVe5DY6uE3L.tW8rN9cM7fA2jK5hG1sP4',
    'Default converter API key - MUST change in production environment', 
    '["convert:pdf", "status:view"]',
    100
) ON CONFLICT (key_hash) DO NOTHING;

-- 插入只读API密钥
-- 密钥明文: pdf2others-readonly-2024-demo
INSERT INTO api_keys (id, name, key_hash, description, permissions, rate_limit_per_hour)
VALUES (
    'readonly-2024-003-demo-uuid-key12345',
    'readonly-default',
    '$2b$12$9I.yAK0l4cQ0nY3RgP8AWf6EZ7vF4M.uX9sO0dN8gB3kL6iH2tQ5',
    'Default readonly API key for status checking - MUST change in production environment',
    '["status:view"]',
    200
) ON CONFLICT (key_hash) DO NOTHING;

-- =============================================
-- 创建视图 (可选)
-- =============================================

-- 文件处理状态视图
CREATE OR REPLACE VIEW file_processing_status AS
SELECT 
    fr.id,
    fr.blake3_hash,
    fr.original_filename,
    fr.file_size_kb,
    fr.collision_id,
    fr.is_processed,
    fr.created_at,
    COUNT(pj.id) as total_jobs,
    COUNT(CASE WHEN pj.status = 'completed' THEN 1 END) as completed_jobs,
    COUNT(CASE WHEN pj.status = 'failed' THEN 1 END) as failed_jobs,
    COUNT(CASE WHEN pj.status = 'pending' THEN 1 END) as pending_jobs,
    COUNT(CASE WHEN pj.status = 'in_progress' THEN 1 END) as in_progress_jobs
FROM file_records fr
LEFT JOIN processing_jobs pj ON fr.id = pj.file_record_id
GROUP BY fr.id, fr.blake3_hash, fr.original_filename, fr.file_size_kb, 
         fr.collision_id, fr.is_processed, fr.created_at;

-- API密钥使用统计视图
CREATE OR REPLACE VIEW api_key_usage_stats AS
SELECT 
    ak.id,
    ak.name,
    ak.usage_count,
    ak.last_used_at,
    COUNT(aul.id) as log_count,
    COUNT(CASE WHEN aul.response_status < 400 THEN 1 END) as successful_requests,
    COUNT(CASE WHEN aul.response_status >= 400 THEN 1 END) as failed_requests,
    AVG(aul.response_time_ms) as avg_response_time_ms,
    COUNT(CASE WHEN aul.accessed_at >= NOW() - INTERVAL '1 hour' THEN 1 END) as requests_last_hour,
    COUNT(CASE WHEN aul.accessed_at >= NOW() - INTERVAL '24 hours' THEN 1 END) as requests_last_24h
FROM api_keys ak
LEFT JOIN api_key_usage_logs aul ON ak.id = aul.api_key_id
GROUP BY ak.id, ak.name, ak.usage_count, ak.last_used_at;

-- =============================================
-- 权限和安全设置
-- =============================================

-- 创建只读用户（可选）
-- DO $$
-- BEGIN
--     IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'pdf2others_readonly') THEN
--         CREATE USER pdf2others_readonly WITH PASSWORD 'your_readonly_password';
--     END IF;
-- END $$;

-- 授予只读权限
-- GRANT CONNECT ON DATABASE pdf2others TO pdf2others_readonly;
-- GRANT USAGE ON SCHEMA public TO pdf2others_readonly;
-- GRANT SELECT ON ALL TABLES IN SCHEMA public TO pdf2others_readonly;
-- GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO pdf2others_readonly;

-- =============================================
-- 完成信息
-- =============================================

-- 输出完成信息
DO $$
BEGIN
    RAISE NOTICE '';
    RAISE NOTICE '========================================';
    RAISE NOTICE 'PDF2OTHERS API 数据库初始化完成！';
    RAISE NOTICE '========================================';
    RAISE NOTICE '';
    RAISE NOTICE '创建的表:';
    RAISE NOTICE '- file_records (文件记录)';
    RAISE NOTICE '- processing_jobs (处理任务)';
    RAISE NOTICE '- api_keys (API密钥)';
    RAISE NOTICE '- api_key_usage_logs (使用日志)';
    RAISE NOTICE '';
    RAISE NOTICE '创建的视图:';
    RAISE NOTICE '- file_processing_status (文件处理状态)';
    RAISE NOTICE '- api_key_usage_stats (API使用统计)';
    RAISE NOTICE '';
    RAISE NOTICE '⚠️  安全提醒:';
    RAISE NOTICE '- 请立即更改默认API密钥';
    RAISE NOTICE '- 定期轮换API密钥';
    RAISE NOTICE '- 监控API使用情况';
    RAISE NOTICE '';
END $$;