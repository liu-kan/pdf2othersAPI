-- =============================================
-- PDF2OTHERS API 数据库补充迁移脚本 (2steps.sql)
-- 在已导入 init_database.sql 基础上的补充内容
-- =============================================

-- =============================================
-- 1. 创建任务队列表 (JobsQueue)
-- =============================================
CREATE TABLE IF NOT EXISTS jobs_queue (
    id BIGSERIAL PRIMARY KEY,
    file_hash VARCHAR(64) NOT NULL,
    collision_id INTEGER NOT NULL DEFAULT 0,
    job_type VARCHAR(50) NOT NULL,
    priority INTEGER NOT NULL DEFAULT 100,
    is_processed BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    processed_at TIMESTAMP WITH TIME ZONE
);

-- =============================================
-- 2. 为 ProcessingJob 表添加 task_id 字段 (如果不存在)
-- =============================================
DO $$ 
BEGIN
    -- 检查 task_id 列是否存在，如果不存在则添加
    IF NOT EXISTS (
        SELECT column_name 
        FROM information_schema.columns 
        WHERE table_name = 'processing_jobs' AND column_name = 'task_id'
    ) THEN
        ALTER TABLE processing_jobs ADD COLUMN task_id VARCHAR(64);
    END IF;
END $$;

-- =============================================
-- 3. 清理受影响的视图
-- =============================================

DROP VIEW IF EXISTS file_processing_status;

-- =============================================
-- 4. 修复 ProcessingJob 表的字段类型和约束
-- =============================================

-- 确保 job_type 字段为字符串类型而不是枚举
DO $$
BEGIN
    -- 检查并修改 job_type 字段类型
    IF EXISTS (
        SELECT 1 FROM information_schema.columns 
        WHERE table_name = 'processing_jobs' 
        AND column_name = 'job_type' 
        AND data_type = 'USER-DEFINED'
    ) THEN
        -- 先删除可能存在的默认值约束
        ALTER TABLE processing_jobs ALTER COLUMN job_type DROP DEFAULT;
        -- 修改列类型为字符串
        ALTER TABLE processing_jobs ALTER COLUMN job_type TYPE VARCHAR(50) USING job_type::TEXT;
    END IF;
END $$;

-- 确保 status 字段为字符串类型而不是枚举
DO $$
BEGIN
    -- 检查并修改 status 字段类型
    IF EXISTS (
        SELECT 1 FROM information_schema.columns 
        WHERE table_name = 'processing_jobs' 
        AND column_name = 'status' 
        AND data_type = 'USER-DEFINED'
    ) THEN
        -- 确保不存在依赖该字段的视图以免阻塞类型变更
        IF EXISTS (
            SELECT 1 FROM pg_views 
            WHERE viewname = 'file_processing_status'
              AND schemaname = ANY (current_schemas(false))
        ) THEN
            EXECUTE 'DROP VIEW IF EXISTS file_processing_status';
        END IF;
        -- 先删除可能存在的默认值约束
        ALTER TABLE processing_jobs ALTER COLUMN status DROP DEFAULT;
        -- 修改列类型为字符串
        ALTER TABLE processing_jobs ALTER COLUMN status TYPE VARCHAR(20) USING status::TEXT;
        -- 重新设置默认值
        ALTER TABLE processing_jobs ALTER COLUMN status SET DEFAULT 'pending';
    END IF;
END $$;

-- 修复 metadata 字段名称 (应该是 job_metadata)
DO $$
BEGIN
    -- 检查是否存在 metadata 字段并且不存在 job_metadata 字段
    IF EXISTS (
        SELECT 1 FROM information_schema.columns 
        WHERE table_name = 'processing_jobs' AND column_name = 'metadata'
    ) AND NOT EXISTS (
        SELECT 1 FROM information_schema.columns 
        WHERE table_name = 'processing_jobs' AND column_name = 'job_metadata'
    ) THEN
        -- 重命名字段
        ALTER TABLE processing_jobs RENAME COLUMN metadata TO job_metadata;
    ELSIF NOT EXISTS (
        SELECT 1 FROM information_schema.columns 
        WHERE table_name = 'processing_jobs' AND column_name = 'job_metadata'
    ) THEN
        -- 如果两个字段都不存在，创建 job_metadata 字段
        ALTER TABLE processing_jobs ADD COLUMN job_metadata JSONB;
    END IF;
END $$;

-- =============================================
-- 5. 创建索引 (jobs_queue 表)
-- =============================================

-- jobs_queue 表的索引
CREATE INDEX IF NOT EXISTS idx_queue_file_hash ON jobs_queue(file_hash);
CREATE INDEX IF NOT EXISTS idx_queue_file_hash_collision ON jobs_queue(file_hash, collision_id);
CREATE INDEX IF NOT EXISTS idx_queue_priority_created ON jobs_queue(priority, created_at);
CREATE INDEX IF NOT EXISTS idx_queue_not_processed ON jobs_queue(is_processed, priority, created_at);
CREATE INDEX IF NOT EXISTS idx_queue_created_at ON jobs_queue(created_at);
CREATE INDEX IF NOT EXISTS idx_queue_job_type ON jobs_queue(job_type);

-- processing_jobs 表的额外索引
CREATE INDEX IF NOT EXISTS idx_processing_jobs_task_id ON processing_jobs(task_id);

-- =============================================
-- 6. 创建触发器 (jobs_queue 表)
-- =============================================

-- jobs_queue 表的更新时间戳触发器 (如果需要)
-- 注意: jobs_queue 表没有 updated_at 字段，所以这里不创建触发器

-- =============================================
-- 7. 数据完整性检查和修复
-- =============================================

-- 检查并修复可能的数据不一致问题
DO $$
BEGIN
    -- 确保所有 processing_jobs 记录都有有效的状态值
    UPDATE processing_jobs 
    SET status = 'pending' 
    WHERE status IS NULL OR status = '';
    
    -- 确保所有 processing_jobs 记录都有有效的任务类型
    UPDATE processing_jobs 
    SET job_type = 'full_conversion' 
    WHERE job_type IS NULL OR job_type = '';
    
    RAISE NOTICE '数据完整性检查完成';
END $$;

-- =============================================
-- 8. 权限设置 (可选)
-- =============================================

-- 为现有用户授予新表的权限
-- GRANT SELECT, INSERT, UPDATE, DELETE ON jobs_queue TO your_app_user;
-- GRANT USAGE, SELECT ON SEQUENCE jobs_queue_id_seq TO your_app_user;

-- =============================================
-- 9. 创建有用的视图
-- =============================================

-- 文件处理状态视图（重新创建以适配新的状态字段类型）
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

-- 任务队列状态视图
CREATE OR REPLACE VIEW queue_status AS
SELECT 
    jq.id,
    jq.file_hash,
    jq.collision_id,
    jq.job_type,
    jq.priority,
    jq.is_processed,
    jq.created_at,
    jq.processed_at,
    CASE 
        WHEN jq.is_processed THEN 'completed'
        ELSE 'pending'
    END as status,
    CASE 
        WHEN jq.processed_at IS NOT NULL THEN 
            EXTRACT(EPOCH FROM (jq.processed_at - jq.created_at))
        ELSE NULL
    END as processing_duration_seconds
FROM jobs_queue jq
ORDER BY jq.priority ASC, jq.created_at ASC;

-- 系统统计视图
CREATE OR REPLACE VIEW system_stats AS
SELECT 
    'file_records' as table_name,
    COUNT(*) as total_count,
    COUNT(CASE WHEN is_processed = true THEN 1 END) as processed_count,
    COUNT(CASE WHEN is_processed = false THEN 1 END) as unprocessed_count
FROM file_records
UNION ALL
SELECT 
    'processing_jobs' as table_name,
    COUNT(*) as total_count,
    COUNT(CASE WHEN status = 'completed' THEN 1 END) as completed_count,
    COUNT(CASE WHEN status IN ('pending', 'in_progress') THEN 1 END) as active_count
FROM processing_jobs
UNION ALL
SELECT 
    'jobs_queue' as table_name,
    COUNT(*) as total_count,
    COUNT(CASE WHEN is_processed = true THEN 1 END) as processed_count,
    COUNT(CASE WHEN is_processed = false THEN 1 END) as pending_count
FROM jobs_queue
UNION ALL
SELECT 
    'api_keys' as table_name,
    COUNT(*) as total_count,
    COUNT(CASE WHEN is_active = true THEN 1 END) as active_count,
    COUNT(CASE WHEN is_active = false THEN 1 END) as inactive_count
FROM api_keys;

-- =============================================
-- 10. 健康检查函数
-- =============================================

-- 创建数据库健康检查函数
CREATE OR REPLACE FUNCTION check_database_health()
RETURNS TABLE(
    check_name TEXT,
    status TEXT,
    details TEXT
) AS $$
BEGIN
    -- 检查必要的表是否存在
    RETURN QUERY
    SELECT 
        'table_existence'::TEXT as check_name,
        CASE 
            WHEN (
                SELECT COUNT(*) FROM information_schema.tables 
                WHERE table_name IN ('file_records', 'processing_jobs', 'api_keys', 'api_key_usage_logs', 'jobs_queue')
            ) = 5 THEN 'OK'
            ELSE 'ERROR'
        END as status,
        'All required tables: ' || (
            SELECT string_agg(table_name, ', ') 
            FROM information_schema.tables 
            WHERE table_name IN ('file_records', 'processing_jobs', 'api_keys', 'api_key_usage_logs', 'jobs_queue')
        ) as details;
    
    -- 检查索引是否存在
    RETURN QUERY
    SELECT 
        'index_health'::TEXT as check_name,
        'OK'::TEXT as status,
        'Indexes count: ' || COUNT(*)::TEXT as details
    FROM pg_indexes 
    WHERE tablename IN ('file_records', 'processing_jobs', 'api_keys', 'api_key_usage_logs', 'jobs_queue');
    
    -- 检查数据统计
    RETURN QUERY
    SELECT 
        'data_stats'::TEXT as check_name,
        'INFO'::TEXT as status,
        'Total records in main tables: ' || (
            (SELECT COUNT(*) FROM file_records) +
            (SELECT COUNT(*) FROM processing_jobs) +
            (SELECT COUNT(*) FROM api_keys) +
            (SELECT COUNT(*) FROM jobs_queue)
        )::TEXT as details;
END;
$$ LANGUAGE plpgsql;

-- =============================================
-- 完成信息输出
-- =============================================

DO $$
BEGIN
    RAISE NOTICE '';
    RAISE NOTICE '========================================';
    RAISE NOTICE 'PDF2OTHERS API 数据库补充迁移完成！';
    RAISE NOTICE '========================================';
    RAISE NOTICE '';
    RAISE NOTICE '新增内容:';
    RAISE NOTICE '- jobs_queue 表及其索引';
    RAISE NOTICE '- processing_jobs.task_id 字段';
    RAISE NOTICE '- 字段类型修复 (job_type, status)';
    RAISE NOTICE '- job_metadata 字段名称修复';
    RAISE NOTICE '- 系统状态视图';
    RAISE NOTICE '- 数据库健康检查函数';
    RAISE NOTICE '';
    RAISE NOTICE '使用方法:';
    RAISE NOTICE '- 查看队列状态: SELECT * FROM queue_status;';
    RAISE NOTICE '- 查看系统统计: SELECT * FROM system_stats;';
    RAISE NOTICE '- 健康检查: SELECT * FROM check_database_health();';
    RAISE NOTICE '';
    RAISE NOTICE '⚠️  提醒:';
    RAISE NOTICE '- 此脚本可以安全地重复执行';
    RAISE NOTICE '- 所有操作都使用了 IF NOT EXISTS 检查';
    RAISE NOTICE '- 建议在生产环境前先在测试环境验证';
    RAISE NOTICE '';
END $$;
