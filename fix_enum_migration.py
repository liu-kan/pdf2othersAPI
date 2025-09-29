#!/usr/bin/env python3
"""
修复枚举类型问题的数据库迁移脚本
"""

import asyncio
import asyncpg
from app.config import settings

async def fix_enum_columns():
    """修复枚举列类型"""
    conn = await asyncpg.connect(settings.database.url)
    
    try:
        print("🔧 开始修复枚举列类型...")
        
        # 先删除依赖的视图
        await conn.execute("DROP VIEW IF EXISTS file_processing_status CASCADE")
        print("✅ 删除依赖视图成功")
        
        # 修改job_type列为varchar
        await conn.execute("""
            ALTER TABLE processing_jobs 
            ALTER COLUMN job_type TYPE VARCHAR(50) 
            USING job_type::text
        """)
        print("✅ job_type列修改成功")
        
        # 修改status列为varchar
        await conn.execute("""
            ALTER TABLE processing_jobs 
            ALTER COLUMN status TYPE VARCHAR(20) 
            USING status::text
        """)
        print("✅ status列修改成功")
        
        # 重新创建视图
        await conn.execute("""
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
                     fr.collision_id, fr.is_processed, fr.created_at
        """)
        print("✅ 重新创建视图成功")
        
        print("🎉 枚举列类型修复完成！")
        
    except Exception as e:
        print(f"❌ 修复失败: {e}")
        raise
    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(fix_enum_columns())