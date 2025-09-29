"""
为ProcessingJob表添加task_id字段的数据库迁移脚本
"""
import asyncio
import sys
from pathlib import Path

# 添加项目根目录到sys.path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from sqlalchemy import text
from app.database import engine

async def add_task_id_column():
    """为ProcessingJob表添加task_id字段"""
    
    # 检查列是否已存在
    check_column_sql = """
    SELECT column_name 
    FROM information_schema.columns 
    WHERE table_name='processing_jobs' AND column_name='task_id';
    """
    
    # 添加task_id列的SQL
    add_column_sql = """
    ALTER TABLE processing_jobs 
    ADD COLUMN IF NOT EXISTS task_id VARCHAR(64);
    """
    
    # 为task_id创建索引
    create_index_sql = """
    CREATE INDEX IF NOT EXISTS idx_processing_jobs_task_id 
    ON processing_jobs (task_id);
    """
    
    async with engine.begin() as conn:
        # 检查列是否已存在
        result = await conn.execute(text(check_column_sql))
        exists = result.fetchone()
        
        if exists:
            print("task_id列已存在，跳过添加")
        else:
            print("添加task_id列...")
            await conn.execute(text(add_column_sql))
            print("task_id列添加成功")
        
        print("创建task_id索引...")
        await conn.execute(text(create_index_sql))
        
        print("ProcessingJob表更新完成！")

async def main():
    """主函数"""
    try:
        await add_task_id_column()
        print("数据库迁移成功完成")
    except Exception as e:
        print(f"数据库迁移失败: {e}")
        sys.exit(1)
    finally:
        await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main())