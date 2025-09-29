"""
添加JobsQueue表的数据库迁移脚本
"""
import asyncio
import sys
from pathlib import Path

# 添加项目根目录到sys.path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from sqlalchemy import text
from app.database import engine
from app.models import JobsQueue

async def create_jobs_queue_table():
    """创建jobs_queue表"""
    
    # 创建表的SQL
    create_table_sql = """
    CREATE TABLE IF NOT EXISTS jobs_queue (
        id BIGSERIAL PRIMARY KEY,
        file_hash VARCHAR(64) NOT NULL,
        collision_id INTEGER NOT NULL DEFAULT 0,
        job_type VARCHAR(50) NOT NULL,
        priority INTEGER NOT NULL DEFAULT 100,
        is_processed BOOLEAN NOT NULL DEFAULT FALSE,
        created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
        processed_at TIMESTAMP WITH TIME ZONE
    );
    """
    
    # 创建索引的SQL
    create_indexes_sql = [
        "CREATE INDEX IF NOT EXISTS idx_queue_file_hash_collision ON jobs_queue (file_hash, collision_id);",
        "CREATE INDEX IF NOT EXISTS idx_queue_priority_created ON jobs_queue (priority, created_at);",
        "CREATE INDEX IF NOT EXISTS idx_queue_not_processed ON jobs_queue (is_processed, priority, created_at);",
        "CREATE INDEX IF NOT EXISTS idx_queue_file_hash ON jobs_queue (file_hash);",
        "CREATE INDEX IF NOT EXISTS idx_queue_created_at ON jobs_queue (created_at);"
    ]
    
    async with engine.begin() as conn:
        print("创建jobs_queue表...")
        await conn.execute(text(create_table_sql))
        
        print("创建索引...")
        for index_sql in create_indexes_sql:
            await conn.execute(text(index_sql))
        
        print("JobsQueue表创建完成！")

async def main():
    """主函数"""
    try:
        await create_jobs_queue_table()
        print("数据库迁移成功完成")
    except Exception as e:
        print(f"数据库迁移失败: {e}")
        sys.exit(1)
    finally:
        await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main())