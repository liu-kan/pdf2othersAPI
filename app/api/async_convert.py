"""
异步任务API端点
"""
import uuid
from datetime import datetime, UTC
from typing import Optional

import structlog
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core import HashCalculator, file_manager, queue_manager, QueueTask
from app.database import get_database_session
from app.models import FileRecord, ProcessingJob, JobType, JobStatus
from app.schemas import (
    OutputFormat, AsyncTaskStatus, JobStatus as SchemaJobStatus,
    SubmitResponse, StatusResponse, ProgressInfo, ConversionResults,
    TaskSubmitRequest
)
from app.api.utils import create_file_record, get_file_by_hash, ensure_original_pdf_cache
from app.auth.permissions import Permission, require_permission


router = APIRouter(prefix="/api/v1", tags=["async-conversion"])
logger = structlog.get_logger(__name__)


@router.post("/convert/submit", response_model=SubmitResponse)
@require_permission(Permission.CONVERT_PDF)
async def submit_conversion_task(
    request: Request,
    file: UploadFile = File(..., description="PDF文件"),
    output_format: str = Form(default="both", description="输出格式: md, txt, both"),
    db: AsyncSession = Depends(get_database_session)
):
    """
    提交PDF转换任务（异步模式）
    """
    task_id = str(uuid.uuid4())
    start_time = datetime.now(UTC)
    
    logger.info("Submitting async conversion task", task_id=task_id, filename=file.filename)
    
    try:
        # 验证文件格式
        if not file.filename.lower().endswith('.pdf'):
            raise HTTPException(
                status_code=400, 
                detail="Only PDF files are supported"
            )
        
        # 验证输出格式
        try:
            output_fmt = OutputFormat(output_format)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid output format. Must be one of: {[fmt.value for fmt in OutputFormat]}"
            )
        
        # 验证文件大小
        file_content = await file.read()
        file_size_mb = len(file_content) / (1024 * 1024)
        
        if file_size_mb > settings.performance.max_file_size_mb:
            raise HTTPException(
                status_code=413,
                detail=f"File too large. Maximum size: {settings.performance.max_file_size_mb}MB"
            )
        
        # 计算文件哈希
        blake3_hash, sha256_hash = HashCalculator.calculate_content_hashes(file_content)
        file_size_kb = len(file_content) // 1024
        
        logger.info(
            "File hash calculated", 
            task_id=task_id,
            blake3_hash=blake3_hash[:8] + "...",
            file_size_kb=file_size_kb
        )
        
        # 检查文件是否已存在
        existing_file = await get_file_by_hash(db, blake3_hash, sha256_hash, file_size_kb)

        cache_valid = True
        cache_path = None
        cached_size_kb = None

        if existing_file:
            cache_valid, cache_path, cached_size_kb = await ensure_original_pdf_cache(
                blake3_hash, existing_file.collision_id, existing_file.file_size_kb
            )

            if not cache_valid:
                logger.warning(
                    "Cached original PDF missing or inconsistent; reprocessing required",
                    task_id=task_id,
                    file_id=existing_file.id,
                    cache_path=str(cache_path) if cache_path else None,
                    expected_size_kb=existing_file.file_size_kb,
                    cached_size_kb=cached_size_kb
                )

                if existing_file.is_processed:
                    existing_file.is_processed = False
                    await db.commit()
                    await db.refresh(existing_file)
                    cache_valid = False

        if existing_file and existing_file.is_processed and cache_valid:
            # 文件已存在且已处理
            logger.info("File already processed", task_id=task_id, file_id=existing_file.id)
            return SubmitResponse(
                status=AsyncTaskStatus.EXISTING_COMPLETED,
                file_hash=blake3_hash,
                collision_id=existing_file.collision_id,
                check_interval_seconds=0,  # 无需等待
                message="文件已存在且已处理完成",
                task_id=task_id,
                created_at=start_time
            )
        
        elif existing_file and not existing_file.is_processed:
            # 文件存在但未处理完成，检查是否有进行中的任务
            processing_jobs = await _get_active_processing_jobs(db, existing_file.id)
            
            if processing_jobs:
                logger.info("File processing in progress", task_id=task_id, file_id=existing_file.id)
                return SubmitResponse(
                    status=AsyncTaskStatus.EXISTING_PENDING,
                    file_hash=blake3_hash,
                    collision_id=existing_file.collision_id,
                    check_interval_seconds=settings.task_check_interval,
                    message="文件正在处理中",
                    task_id=processing_jobs[0].task_id or task_id,
                    created_at=start_time
                )
        
        # 创建或更新文件记录
        file_record = await create_file_record(
            db, blake3_hash, sha256_hash, file_size_kb, file.filename
        )
        
        # 保存上传的文件
        pdf_path = await file_manager.save_uploaded_file(
            file_content, blake3_hash, file_record.collision_id
        )
        
        logger.info(
            "File saved", 
            task_id=task_id,
            file_id=file_record.id,
            collision_id=file_record.collision_id
        )
        
        # 创建处理任务记录
        processing_job = ProcessingJob(
            file_record_id=file_record.id,
            job_type=JobType.FULL_CONVERSION.value,
            status=JobStatus.PENDING.value,
            task_id=task_id
        )
        db.add(processing_job)
        await db.commit()
        
        # 添加任务到队列
        queue_task = QueueTask(
            file_hash=blake3_hash,
            collision_id=file_record.collision_id,
            job_type=JobType.FULL_CONVERSION.value,
            priority=100,
            task_id=task_id,
            created_at=start_time
        )
        
        success = await queue_manager.add_task(queue_task)
        
        if not success:
            raise HTTPException(
                status_code=500,
                detail="Failed to add task to processing queue"
            )
        
        logger.info(
            "Task submitted successfully",
            task_id=task_id,
            file_id=file_record.id,
            collision_id=file_record.collision_id
        )
        
        # 确定状态和消息
        if file_record.collision_id > 0:
            status = AsyncTaskStatus.COLLISION_RESOLVED
            message = f"哈希碰撞已解决 (collision_id: {file_record.collision_id})，任务已提交"
        else:
            status = AsyncTaskStatus.ACCEPTED
            message = "文件已接收，任务已启动"
        
        return SubmitResponse(
            status=status,
            file_hash=blake3_hash,
            collision_id=file_record.collision_id,
            check_interval_seconds=settings.task_check_interval,
            message=message,
            task_id=task_id,
            created_at=start_time
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "Task submission failed",
            task_id=task_id,
            error=str(e),
            exc_info=True
        )
        raise HTTPException(status_code=500, detail=f"Task submission failed: {str(e)}")


@router.get("/convert/status", response_model=StatusResponse)
@require_permission(Permission.CONVERT_PDF)
async def get_conversion_status(
    request: Request,
    hash: str,
    cid: int,
    db: AsyncSession = Depends(get_database_session)
):
    """
    查询转换任务状态
    """
    logger.info("Querying conversion status", file_hash=hash[:8] + "...", collision_id=cid)
    
    try:
        # 查找文件记录
        file_record = await _get_file_record_by_hash_and_collision(db, hash, cid)
        
        if not file_record:
            raise HTTPException(
                status_code=404,
                detail="File not found"
            )
        
        # 查找最新的处理任务
        processing_job = await _get_latest_processing_job(db, file_record.id)
        
        if not processing_job:
            raise HTTPException(
                status_code=404,
                detail="Processing job not found"
            )
        
        # 构建响应
        response = StatusResponse(
            status=SchemaJobStatus(processing_job.status),
            file_hash=hash,
            collision_id=cid,
            check_interval_seconds=settings.task_check_interval,
            task_id=processing_job.task_id,
            created_at=processing_job.created_at
        )
        
        # 根据任务状态填充不同的信息
        if processing_job.status == JobStatus.COMPLETED.value:
            # 任务完成，返回结果文件URL
            response.check_interval_seconds = 0
            response.results = await _build_conversion_results(file_record)
            
        elif processing_job.status == JobStatus.IN_PROGRESS.value:
            # 任务进行中，返回进度信息
            progress_info = processing_job.get_progress_info()
            if progress_info:
                response.progress = ProgressInfo(**progress_info)
            
            # 估算完成时间
            estimated_completion = processing_job.estimate_completion_time()
            if estimated_completion:
                response.estimated_completion = estimated_completion
                
        elif processing_job.status == JobStatus.FAILED.value:
            # 任务失败，返回错误信息
            response.check_interval_seconds = 0
            response.error_message = processing_job.error_message or "Processing failed"
            
        elif processing_job.status == JobStatus.PENDING.value:
            # 任务等待中
            response.check_interval_seconds = settings.async_task.task_check_interval
        
        logger.info(
            "Status query completed",
            file_hash=hash[:8] + "...",
            collision_id=cid,
            status=processing_job.status
        )
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "Status query failed",
            file_hash=hash[:8] + "...",
            collision_id=cid,
            error=str(e),
            exc_info=True
        )
        raise HTTPException(status_code=500, detail=f"Status query failed: {str(e)}")


async def _get_active_processing_jobs(db: AsyncSession, file_record_id: int) -> list:
    """获取活跃的处理任务"""
    from sqlalchemy import select
    
    stmt = select(ProcessingJob).where(
        ProcessingJob.file_record_id == file_record_id,
        ProcessingJob.status.in_([JobStatus.PENDING.value, JobStatus.IN_PROGRESS.value])
    )
    
    result = await db.execute(stmt)
    return result.scalars().all()


async def _get_file_record_by_hash_and_collision(
    db: AsyncSession, blake3_hash: str, collision_id: int
) -> Optional[FileRecord]:
    """根据哈希和碰撞ID查找文件记录"""
    from sqlalchemy import select
    
    stmt = select(FileRecord).where(
        FileRecord.blake3_hash == blake3_hash,
        FileRecord.collision_id == collision_id
    )
    
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def _get_latest_processing_job(db: AsyncSession, file_record_id: int) -> Optional[ProcessingJob]:
    """获取最新的处理任务"""
    from sqlalchemy import select
    
    stmt = select(ProcessingJob).where(
        ProcessingJob.file_record_id == file_record_id
    ).order_by(
        ProcessingJob.created_at.desc()
    ).limit(1)
    
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def _build_conversion_results(file_record: FileRecord) -> ConversionResults:
    """构建转换结果"""
    blake3_hash = file_record.blake3_hash
    collision_id = file_record.collision_id
    
    results = ConversionResults()
    
    # 检查Markdown文件
    md_path = file_manager.get_storage_path(blake3_hash, collision_id, "md")
    if md_path.exists():
        md_url = f"{settings.api.base_url}/md/{blake3_hash}/{collision_id}.md"
        results.markdown = {
            "url": md_url,
            "size": md_path.stat().st_size
        }
    
    # 检查文本文件
    txt_path = file_manager.get_storage_path(blake3_hash, collision_id, "txt")
    if txt_path.exists():
        txt_url = f"{settings.api.base_url}/txt/{blake3_hash}/{collision_id}.txt"
        results.txt = {
            "url": txt_url,
            "size": txt_path.stat().st_size
        }
    
    # 检查图片文件
    images_dir = file_manager.get_images_dir(blake3_hash, collision_id)
    if images_dir.exists():
        for image_file in images_dir.glob("*"):
            if image_file.is_file():
                image_url = f"{settings.api.base_url}/images/{blake3_hash}/{collision_id}/{image_file.name}"
                results.images.append({
                    "filename": image_file.name,
                    "url": image_url,
                    "size": image_file.stat().st_size
                })
    
    return results
