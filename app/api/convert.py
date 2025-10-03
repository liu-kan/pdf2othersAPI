"""
PDF转换API端点
"""
import asyncio
import uuid
from datetime import datetime, UTC
from pathlib import Path
from typing import Dict, Any

import structlog
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core import HashCalculator, file_manager, mineru_client, pandoc_client
from app.database import get_database_session
from app.models import FileRecord, ProcessingJob, JobType, JobStatus
from app.schemas import (
    ConvertRequest, ConvertResponse, ConvertResult, FileInfo, 
    OutputFormat, ConvertErrorResponse
)
from app.api.utils import create_file_record, get_file_by_hash, ensure_original_pdf_cache
from app.auth.permissions import Permission, require_permission


router = APIRouter(prefix="/api/v1", tags=["conversion"])
logger = structlog.get_logger(__name__)


@router.post("/convert", response_model=ConvertResponse)
@require_permission(Permission.CONVERT_PDF)
async def convert_pdf(
    request: Request,
    file: UploadFile = File(..., description="PDF文件"),
    output_format: str = Form(default="both", description="输出格式: md, txt, both"),
    db: AsyncSession = Depends(get_database_session)
):
    """
    转换PDF文件为Markdown和/或文本格式
    """
    task_id = str(uuid.uuid4())
    start_time = datetime.now(UTC)
    
    logger.info("Starting PDF conversion", task_id=task_id, filename=file.filename)
    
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
            # 文件已存在且已处理，直接返回结果
            logger.info("File already processed", task_id=task_id, file_id=existing_file.id)
            return await _build_response_from_existing(existing_file, task_id, start_time)
        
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
        
        # 执行转换
        conversion_results = await _perform_conversion(
            file_record, pdf_path, output_fmt, task_id, db
        )

        # 标记文件为已处理
        file_record.is_processed = True
        await db.commit()

        # 构建响应
        processing_time = (datetime.now(UTC) - start_time).total_seconds()
        
        response = ConvertResponse(
            task_id=task_id,
            file_hash=blake3_hash,
            collision_id=file_record.collision_id,
            results=conversion_results["results"],
            images=conversion_results["images"],
            processing_time=processing_time,
            created_at=start_time
        )
        
        logger.info(
            "Conversion completed successfully",
            task_id=task_id,
            processing_time=processing_time
        )
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "Conversion failed",
            task_id=task_id,
            error=str(e),
            exc_info=True
        )
        raise HTTPException(status_code=500, detail=f"Conversion failed: {str(e)}")


async def _perform_conversion(
    file_record: FileRecord,
    pdf_path: Path,
    output_format: OutputFormat,
    task_id: str,
    db: AsyncSession
) -> Dict[str, Any]:
    """执行文件转换"""
    blake3_hash = file_record.blake3_hash
    collision_id = file_record.collision_id
    
    results = {"results": {}, "images": []}
    
    # 创建临时工作目录
    temp_dir = file_manager.get_temp_dir(blake3_hash, collision_id)
    
    try:
        # 步骤1: PDF转Markdown
        logger.info("Starting PDF to Markdown conversion", task_id=task_id)
        
        # 创建处理任务记录
        md_job = ProcessingJob(
            file_record_id=file_record.id,
            job_type=JobType.PDF_TO_MD.value,
            status=JobStatus.IN_PROGRESS.value
        )
        md_job.mark_started()
        db.add(md_job)
        await db.commit()
        
        try:
            # 使用MinerU转换
            mineru_result = await mineru_client.convert_pdf_to_markdown(
                pdf_path, temp_dir
            )
            
            if not mineru_result.get("markdown_file"):
                raise RuntimeError("MinerU did not generate markdown file")
            
            # 移动Markdown文件到最终位置
            md_storage_path = file_manager.get_storage_path(blake3_hash, collision_id, "md")
            await file_manager.move_file(mineru_result["markdown_file"], md_storage_path)
            
            # 处理图片文件
            images_info = await _handle_images(
                mineru_result.get("images", []), blake3_hash, collision_id
            )
            results["images"] = images_info
            
            # 构建Markdown结果
            if output_format in [OutputFormat.MARKDOWN, OutputFormat.BOTH]:
                md_url = f"{settings.api.base_url}/md/{blake3_hash}/{collision_id}.md"
                results["results"]["markdown"] = ConvertResult(
                    url=md_url,
                    size=md_storage_path.stat().st_size
                )
            
            md_job.mark_completed({"output_file": str(md_storage_path)})
            await db.commit()
            
            logger.info("PDF to Markdown conversion completed", task_id=task_id)
            
        except Exception as e:
            md_job.mark_failed(str(e))
            await db.commit()
            raise
        
        # 步骤2: Markdown转文本（如果需要）
        if output_format in [OutputFormat.TEXT, OutputFormat.BOTH]:
            logger.info("Starting Markdown to Text conversion", task_id=task_id)
            
            txt_job = ProcessingJob(
                file_record_id=file_record.id,
                job_type=JobType.MD_TO_TXT.value,
                status=JobStatus.IN_PROGRESS.value
            )
            txt_job.mark_started()
            db.add(txt_job)
            await db.commit()
            
            try:
                # 使用Pandoc转换
                txt_storage_path = file_manager.get_storage_path(blake3_hash, collision_id, "txt")
                pandoc_result = await pandoc_client.convert_markdown_to_txt(
                    md_storage_path, txt_storage_path
                )
                
                # 构建文本结果
                txt_url = f"{settings.api.base_url}/txt/{blake3_hash}/{collision_id}.txt"
                results["results"]["txt"] = ConvertResult(
                    url=txt_url,
                    size=txt_storage_path.stat().st_size
                )
                
                txt_job.mark_completed({"output_file": str(txt_storage_path)})
                await db.commit()
                
                logger.info("Markdown to Text conversion completed", task_id=task_id)
                
            except Exception as e:
                txt_job.mark_failed(str(e))
                await db.commit()
                raise
        
        return results
        
    finally:
        # 清理临时文件
        try:
            if temp_dir.exists():
                import shutil
                shutil.rmtree(temp_dir)
        except Exception as e:
            logger.warning("Failed to cleanup temp directory", error=str(e))


async def _handle_images(
    image_files: list, blake3_hash: str, collision_id: int
) -> list:
    """处理图片文件"""
    images_info = []
    
    if not image_files:
        return images_info
    
    images_dir = file_manager.get_images_dir(blake3_hash, collision_id)
    
    for image_path in image_files:
        try:
            image_path = Path(image_path)
            if not image_path.exists():
                continue
            
            # 移动图片到最终位置
            final_image_path = images_dir / image_path.name
            await file_manager.move_file(image_path, final_image_path)
            
            # 构建图片信息
            image_url = f"{settings.api.base_url}/images/{blake3_hash}/{collision_id}/{image_path.name}"
            images_info.append(FileInfo(
                filename=image_path.name,
                url=image_url,
                size=final_image_path.stat().st_size
            ))
            
        except Exception as e:
            logger.warning(f"Failed to handle image {image_path}", error=str(e))
    
    return images_info


async def _build_response_from_existing(
    file_record: FileRecord, task_id: str, start_time: datetime
) -> ConvertResponse:
    """从现有文件记录构建响应"""
    blake3_hash = file_record.blake3_hash
    collision_id = file_record.collision_id
    
    results = {}
    images = []
    
    # 检查Markdown文件
    md_path = file_manager.get_storage_path(blake3_hash, collision_id, "md")
    if md_path.exists():
        md_url = f"{settings.api.base_url}/md/{blake3_hash}/{collision_id}.md"
        results["markdown"] = ConvertResult(
            url=md_url,
            size=md_path.stat().st_size
        )
    
    # 检查文本文件
    txt_path = file_manager.get_storage_path(blake3_hash, collision_id, "txt")
    if txt_path.exists():
        txt_url = f"{settings.api.base_url}/txt/{blake3_hash}/{collision_id}.txt"
        results["txt"] = ConvertResult(
            url=txt_url,
            size=txt_path.stat().st_size
        )
    
    # 检查图片文件
    images_dir = file_manager.get_images_dir(blake3_hash, collision_id)
    if images_dir.exists():
        for image_file in images_dir.glob("*"):
            if image_file.is_file():
                image_url = f"{settings.api.base_url}/images/{blake3_hash}/{collision_id}/{image_file.name}"
                images.append(FileInfo(
                    filename=image_file.name,
                    url=image_url,
                    size=image_file.stat().st_size
                ))
    
    processing_time = (datetime.now(UTC) - start_time).total_seconds()
    
    return ConvertResponse(
        task_id=task_id,
        file_hash=blake3_hash,
        collision_id=collision_id,
        results=results,
        images=images,
        processing_time=processing_time,
        created_at=start_time
    )
