"""
静态文件服务API端点
"""
from pathlib import Path

import structlog
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.config import settings
from app.core import file_manager


router = APIRouter(tags=["static"])
logger = structlog.get_logger(__name__)


@router.get("/md/{blake3_hash}/{collision_id}.md")
async def download_markdown(blake3_hash: str, collision_id: int):
    """
    下载Markdown文件
    """
    try:
        file_path = file_manager.get_storage_path(blake3_hash, collision_id, "md")
        
        # 如果新路径不存在，尝试旧路径（向后兼容）
        if not file_path.exists():
            legacy_path = file_manager.get_legacy_storage_path(blake3_hash, collision_id, "md")
            if legacy_path.exists():
                file_path = legacy_path
                logger.info("Using legacy path for markdown file",
                           blake3_hash=blake3_hash, collision_id=collision_id)
        
        if not file_path.exists():
            logger.warning(
                "Markdown file not found",
                blake3_hash=blake3_hash,
                collision_id=collision_id,
                new_path=str(file_manager.get_storage_path(blake3_hash, collision_id, "md")),
                legacy_path=str(file_manager.get_legacy_storage_path(blake3_hash, collision_id, "md"))
            )
            raise HTTPException(status_code=404, detail="Markdown file not found")
        
        logger.info(
            "Serving markdown file",
            blake3_hash=blake3_hash,
            collision_id=collision_id,
            file_size=file_path.stat().st_size
        )
        
        return FileResponse(
            path=file_path,
            media_type="text/markdown",
            filename=f"{collision_id}.md",
            headers={
                "Content-Disposition": f"attachment; filename={collision_id}.md"
            }
        )
        
    except Exception as e:
        logger.error(
            "Error serving markdown file",
            blake3_hash=blake3_hash,
            collision_id=collision_id,
            error=str(e)
        )
        raise HTTPException(status_code=500, detail="Error serving file")


@router.get("/txt/{blake3_hash}/{collision_id}.txt")
async def download_text(blake3_hash: str, collision_id: int):
    """
    下载文本文件
    """
    try:
        file_path = file_manager.get_storage_path(blake3_hash, collision_id, "txt")
        
        # 如果新路径不存在，尝试旧路径（向后兼容）
        if not file_path.exists():
            legacy_path = file_manager.get_legacy_storage_path(blake3_hash, collision_id, "txt")
            if legacy_path.exists():
                file_path = legacy_path
                logger.info("Using legacy path for text file",
                           blake3_hash=blake3_hash, collision_id=collision_id)
        
        if not file_path.exists():
            logger.warning(
                "Text file not found",
                blake3_hash=blake3_hash,
                collision_id=collision_id,
                new_path=str(file_manager.get_storage_path(blake3_hash, collision_id, "txt")),
                legacy_path=str(file_manager.get_legacy_storage_path(blake3_hash, collision_id, "txt"))
            )
            raise HTTPException(status_code=404, detail="Text file not found")
        
        logger.info(
            "Serving text file",
            blake3_hash=blake3_hash,
            collision_id=collision_id,
            file_size=file_path.stat().st_size
        )
        
        return FileResponse(
            path=file_path,
            media_type="text/plain",
            filename=f"{collision_id}.txt",
            headers={
                "Content-Disposition": f"attachment; filename={collision_id}.txt"
            }
        )
        
    except Exception as e:
        logger.error(
            "Error serving text file",
            blake3_hash=blake3_hash,
            collision_id=collision_id,
            error=str(e)
        )
        raise HTTPException(status_code=500, detail="Error serving file")


@router.get("/images/{blake3_hash}/{collision_id}/{filename}")
async def download_image(blake3_hash: str, collision_id: int, filename: str):
    """
    下载图片文件
    """
    try:
        images_dir = file_manager.get_images_dir(blake3_hash, collision_id)
        file_path = images_dir / filename
        
        # 如果新路径不存在，尝试旧路径（向后兼容）
        if not file_path.exists():
            legacy_storage_dir = file_manager.storage_config.pdfs_path / blake3_hash / str(collision_id)
            legacy_images_dir = legacy_storage_dir / "images"
            legacy_path = legacy_images_dir / filename
            if legacy_path.exists():
                file_path = legacy_path
                logger.info("Using legacy path for image file",
                           blake3_hash=blake3_hash, collision_id=collision_id, filename=filename)
        
        if not file_path.exists():
            logger.warning(
                "Image file not found",
                blake3_hash=blake3_hash,
                collision_id=collision_id,
                filename=filename,
                new_path=str(images_dir / filename),
                legacy_path=str(file_manager.storage_config.pdfs_path / blake3_hash / str(collision_id) / "images" / filename)
            )
            raise HTTPException(status_code=404, detail="Image file not found")
        
        # 验证文件是图片格式
        valid_extensions = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.svg', '.webp'}
        if file_path.suffix.lower() not in valid_extensions:
            raise HTTPException(status_code=400, detail="Invalid image format")
        
        logger.info(
            "Serving image file",
            blake3_hash=blake3_hash,
            collision_id=collision_id,
            filename=filename,
            file_size=file_path.stat().st_size
        )
        
        # 根据文件扩展名确定媒体类型
        media_type_map = {
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.png': 'image/png',
            '.gif': 'image/gif',
            '.bmp': 'image/bmp',
            '.svg': 'image/svg+xml',
            '.webp': 'image/webp'
        }
        
        media_type = media_type_map.get(file_path.suffix.lower(), 'application/octet-stream')
        
        return FileResponse(
            path=file_path,
            media_type=media_type,
            filename=filename,
            headers={
                "Content-Disposition": f"inline; filename={filename}"
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "Error serving image file",
            blake3_hash=blake3_hash,
            collision_id=collision_id,
            filename=filename,
            error=str(e)
        )
        raise HTTPException(status_code=500, detail="Error serving file")


@router.get("/pdf/{blake3_hash}/{collision_id}.pdf")
async def download_original_pdf(blake3_hash: str, collision_id: int):
    """
    下载原始PDF文件
    """
    try:
        file_path = file_manager.get_storage_path(blake3_hash, collision_id, "pdf")
        
        # 如果新路径不存在，尝试旧路径（向后兼容）
        if not file_path.exists():
            legacy_path = file_manager.get_legacy_storage_path(blake3_hash, collision_id, "pdf")
            if legacy_path.exists():
                file_path = legacy_path
                logger.info("Using legacy path for PDF file",
                           blake3_hash=blake3_hash, collision_id=collision_id)
        
        if not file_path.exists():
            logger.warning(
                "PDF file not found",
                blake3_hash=blake3_hash,
                collision_id=collision_id,
                new_path=str(file_manager.get_storage_path(blake3_hash, collision_id, "pdf")),
                legacy_path=str(file_manager.get_legacy_storage_path(blake3_hash, collision_id, "pdf"))
            )
            raise HTTPException(status_code=404, detail="PDF file not found")
        
        logger.info(
            "Serving PDF file",
            blake3_hash=blake3_hash,
            collision_id=collision_id,
            file_size=file_path.stat().st_size
        )
        
        return FileResponse(
            path=file_path,
            media_type="application/pdf",
            filename=f"{collision_id}.pdf",
            headers={
                "Content-Disposition": f"attachment; filename={collision_id}.pdf"
            }
        )
        
    except Exception as e:
        logger.error(
            "Error serving PDF file",
            blake3_hash=blake3_hash,
            collision_id=collision_id,
            error=str(e)
        )
        raise HTTPException(status_code=500, detail="Error serving file")