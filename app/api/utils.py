"""
API工具函数
"""
from pathlib import Path
from typing import Optional, Tuple

import structlog
from sqlalchemy import and_, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from app.core import file_manager
from app.models import FileRecord


logger = structlog.get_logger(__name__)


async def get_file_by_hash(
    db: AsyncSession,
    blake3_hash: str,
    sha256_hash: str,
    file_size_kb: int
) -> Optional[FileRecord]:
    """根据哈希值查找文件记录"""
    stmt = select(FileRecord).where(
        and_(
            FileRecord.blake3_hash == blake3_hash,
            FileRecord.sha256_hash == sha256_hash,
            FileRecord.file_size_kb == file_size_kb
        )
    )
    
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def get_max_collision_id(db: AsyncSession, blake3_hash: str) -> Optional[int]:
    """获取指定哈希值的最大碰撞ID"""
    stmt = select(func.max(FileRecord.collision_id)).where(
        FileRecord.blake3_hash == blake3_hash
    )
    
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def create_file_record(
    db: AsyncSession,
    blake3_hash: str,
    sha256_hash: str,
    file_size_kb: int,
    original_filename: Optional[str] = None,
    max_retries: int = 3
) -> FileRecord:
    """创建文件记录，处理碰撞"""
    for attempt in range(max_retries):
        try:
            # 检查是否存在相同哈希和内容的文件
            existing = await get_file_by_hash(db, blake3_hash, sha256_hash, file_size_kb)
            if existing:
                return existing
            
            # 获取下一个可用的碰撞ID
            max_collision_id = await get_max_collision_id(db, blake3_hash)
            collision_id = (max_collision_id + 1) if max_collision_id is not None else 0
            
            # 创建新记录
            file_record = FileRecord(
                blake3_hash=blake3_hash,
                sha256_hash=sha256_hash,
                file_size_kb=file_size_kb,
                collision_id=collision_id,
                original_filename=original_filename,
                is_processed=False
            )
            
            db.add(file_record)
            await db.commit()
            await db.refresh(file_record)
            
            return file_record
            
        except IntegrityError:
            await db.rollback()
            if attempt == max_retries - 1:
                raise RuntimeError("Failed to create file record after multiple attempts")
            continue


async def get_file_by_id(db: AsyncSession, file_id: int) -> Optional[FileRecord]:
    """根据ID获取文件记录"""
    stmt = select(FileRecord).where(FileRecord.id == file_id)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def get_files_paginated(
    db: AsyncSession,
    page: int = 1,
    size: int = 20,
    blake3_hash: Optional[str] = None,
    original_filename: Optional[str] = None,
    is_processed: Optional[bool] = None
):
    """分页获取文件列表"""
    # 构建查询条件
    conditions = []
    
    if blake3_hash:
        conditions.append(FileRecord.blake3_hash == blake3_hash)
    
    if original_filename:
        conditions.append(FileRecord.original_filename.ilike(f"%{original_filename}%"))
    
    if is_processed is not None:
        conditions.append(FileRecord.is_processed == is_processed)
    
    # 构建基础查询
    base_query = select(FileRecord)
    if conditions:
        base_query = base_query.where(and_(*conditions))
    
    # 获取总数
    count_query = select(func.count()).select_from(base_query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar()
    
    # 获取分页数据
    offset = (page - 1) * size
    query = base_query.order_by(desc(FileRecord.created_at)).offset(offset).limit(size)
    
    result = await db.execute(query)
    items = result.scalars().all()
    
    return {
        "total": total,
        "items": items,
        "page": page,
        "size": size
    }


async def ensure_original_pdf_cache(
    blake3_hash: str,
    collision_id: int,
    expected_size_kb: int
) -> Tuple[bool, Optional[Path], Optional[int]]:
    """确认原始PDF缓存是否存在且大小匹配，如必要时从旧路径迁移"""

    primary_path = file_manager.get_storage_path(
        blake3_hash, collision_id, "pdf", ensure_dir=False
    )

    if primary_path.exists():
        actual_size_kb = primary_path.stat().st_size // 1024
        if actual_size_kb == expected_size_kb:
            return True, primary_path, actual_size_kb
        return False, primary_path, actual_size_kb

    legacy_path = file_manager.get_legacy_storage_path(
        blake3_hash, collision_id, "pdf", ensure_dir=False
    )

    if legacy_path.exists():
        actual_size_kb = legacy_path.stat().st_size // 1024
        if actual_size_kb == expected_size_kb:
            try:
                await file_manager.move_file(legacy_path, primary_path)
                return True, primary_path, actual_size_kb
            except Exception as exc:
                logger.warning(
                    "Failed to migrate legacy PDF cache",
                    blake3_hash=blake3_hash,
                    collision_id=collision_id,
                    legacy_path=str(legacy_path),
                    new_path=str(primary_path),
                    error=str(exc)
                )
                return True, legacy_path, actual_size_kb

        return False, legacy_path, actual_size_kb

    return False, primary_path, None
