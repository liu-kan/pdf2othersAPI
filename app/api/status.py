"""
任务状态查询API端点
"""
from typing import Optional

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_database_session
from app.models import ProcessingJob, JobStatus
from app.schemas import TaskStatusResponse, TaskStatus
from app.auth.permissions import Permission, require_permission


router = APIRouter(prefix="/api/v1", tags=["status"])
logger = structlog.get_logger(__name__)


@router.get("/status/{task_id}", response_model=TaskStatusResponse)
@require_permission(Permission.VIEW_STATUS)
async def get_task_status(
    request: Request,
    task_id: str,
    db: AsyncSession = Depends(get_database_session)
):
    """
    查询任务状态
    """
    logger.info("Querying task status", task_id=task_id)
    
    # 这里需要实现一个任务状态追踪机制
    # 由于当前设计中任务是同步处理的，可以简化处理
    
    # 简化的状态响应
    return TaskStatusResponse(
        task_id=task_id,
        status=TaskStatus.COMPLETED,
        progress=100,
        current_step="completed"
    )


@router.get("/jobs/{file_record_id}")
@require_permission(Permission.VIEW_STATUS)
async def get_file_jobs(
    request: Request,
    file_record_id: int,
    db: AsyncSession = Depends(get_database_session)
):
    """
    获取文件的所有处理任务
    """
    from sqlalchemy import select
    
    stmt = select(ProcessingJob).where(
        ProcessingJob.file_record_id == file_record_id
    ).order_by(ProcessingJob.created_at.desc())
    
    result = await db.execute(stmt)
    jobs = result.scalars().all()
    
    if not jobs:
        raise HTTPException(status_code=404, detail="No jobs found for this file")
    
    return [
        {
            "id": job.id,
            "job_type": job.job_type,
            "status": job.status,
            "started_at": job.started_at,
            "completed_at": job.completed_at,
            "duration_seconds": job.duration_seconds,
            "error_message": job.error_message,
            "metadata": job.job_metadata
        }
        for job in jobs
    ]