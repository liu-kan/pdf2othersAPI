"""静态文件服务 API 端点"""
from pathlib import Path
from typing import Optional

import structlog
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.core import file_manager


router = APIRouter(tags=["static"])
logger = structlog.get_logger(__name__)


CACHE_CONTROL = "public, max-age=31536000, immutable"


def _resolve_cached_file(blake3_hash: str, collision_id: int, file_type: str) -> Optional[Path]:
    """Resolve the primary or legacy cached file for the given type."""
    primary_path = file_manager.get_storage_path(
        blake3_hash, collision_id, file_type, ensure_dir=False
    )
    if primary_path.exists():
        return primary_path

    legacy_path = file_manager.get_legacy_storage_path(
        blake3_hash, collision_id, file_type, ensure_dir=False
    )
    if legacy_path.exists():
        logger.info(
            "Serving cached file from legacy path",
            blake3_hash=blake3_hash,
            collision_id=collision_id,
            file_type=file_type
        )
        return legacy_path

    return None


def _etag_for(stat_result) -> str:
    return f"W/\"{stat_result.st_mtime_ns}-{stat_result.st_size}\""


def _build_file_response(
    file_path: Path,
    filename: str,
    media_type: str,
    disposition: str = "attachment"
) -> FileResponse:
    stat_result = file_path.stat()
    headers = {
        "Cache-Control": CACHE_CONTROL,
        "ETag": _etag_for(stat_result),
        "Content-Disposition": f"{disposition}; filename={filename}"
    }
    return FileResponse(
        path=file_path,
        media_type=media_type,
        filename=filename,
        headers=headers,
        stat_result=stat_result
    )


@router.get("/md/{blake3_hash}/{collision_id}.md")
async def download_markdown(blake3_hash: str, collision_id: int):
    """下载 Markdown 文件"""
    try:
        file_path = _resolve_cached_file(blake3_hash, collision_id, "md")
        if not file_path:
            logger.warning(
                "Markdown file not found",
                blake3_hash=blake3_hash,
                collision_id=collision_id
            )
            raise HTTPException(status_code=404, detail="Markdown file not found")

        logger.debug(
            "Serving markdown file",
            blake3_hash=blake3_hash,
            collision_id=collision_id
        )
        return _build_file_response(file_path, f"{collision_id}.md", "text/markdown")

    except HTTPException:
        raise
    except Exception as exc:
        logger.error(
            "Error serving markdown file",
            blake3_hash=blake3_hash,
            collision_id=collision_id,
            error=str(exc)
        )
        raise HTTPException(status_code=500, detail="Error serving file")


@router.get("/txt/{blake3_hash}/{collision_id}.txt")
async def download_text(blake3_hash: str, collision_id: int):
    """
    下载文本文件
    """
    try:
        file_path = _resolve_cached_file(blake3_hash, collision_id, "txt")
        if not file_path:
            logger.warning(
                "Text file not found",
                blake3_hash=blake3_hash,
                collision_id=collision_id
            )
            raise HTTPException(status_code=404, detail="Text file not found")

        logger.debug(
            "Serving text file",
            blake3_hash=blake3_hash,
            collision_id=collision_id
        )
        return _build_file_response(file_path, f"{collision_id}.txt", "text/plain")

    except HTTPException:
        raise
    except Exception as exc:
        logger.error(
            "Error serving text file",
            blake3_hash=blake3_hash,
            collision_id=collision_id,
            error=str(exc)
        )
        raise HTTPException(status_code=500, detail="Error serving file")


@router.get("/images/{blake3_hash}/{collision_id}/{filename}")
async def download_image(blake3_hash: str, collision_id: int, filename: str):
    """
    下载图片文件
    """
    try:
        images_dir = file_manager.get_images_dir(blake3_hash, collision_id, ensure_dir=False)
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
        
        logger.debug(
            "Serving image file",
            blake3_hash=blake3_hash,
            collision_id=collision_id,
            filename=filename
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
        return _build_file_response(file_path, filename, media_type, disposition="inline")
        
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
        file_path = _resolve_cached_file(blake3_hash, collision_id, "pdf")
        if not file_path:
            logger.warning(
                "PDF file not found",
                blake3_hash=blake3_hash,
                collision_id=collision_id
            )
            raise HTTPException(status_code=404, detail="PDF file not found")

        logger.debug(
            "Serving PDF file",
            blake3_hash=blake3_hash,
            collision_id=collision_id
        )
        return _build_file_response(file_path, f"{collision_id}.pdf", "application/pdf")

    except HTTPException:
        raise
    except Exception as exc:
        logger.error(
            "Error serving PDF file",
            blake3_hash=blake3_hash,
            collision_id=collision_id,
            error=str(exc)
        )
        raise HTTPException(status_code=500, detail="Error serving file")
