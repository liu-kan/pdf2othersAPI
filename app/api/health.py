"""
健康检查和系统信息API端点
"""
from datetime import datetime, UTC

import structlog
from fastapi import APIRouter

from app import __version__
from app.config import settings
from app.core import mineru_client, pandoc_client
from app.schemas import HealthCheckResponse, SystemInfo, UploadLimits


router = APIRouter(tags=["system"])
logger = structlog.get_logger(__name__)


@router.get("/health", response_model=HealthCheckResponse)
async def health_check():
    """
    健康检查端点
    """
    dependencies = {}
    
    # 检查vLLM服务
    try:
        vllm_healthy = await mineru_client.check_vllm_health()
        dependencies["vllm"] = vllm_healthy
    except Exception:
        dependencies["vllm"] = False
    
    # 检查Pandoc
    try:
        pandoc_available = await pandoc_client.check_pandoc_availability()
        dependencies["pandoc"] = pandoc_available
    except Exception:
        dependencies["pandoc"] = False
    
    # 确定整体状态
    all_healthy = all(dependencies.values())
    status = "healthy" if all_healthy else "degraded"
    
    return HealthCheckResponse(
        status=status,
        timestamp=datetime.now(UTC),
        version=__version__,
        dependencies=dependencies
    )


@router.get("/info", response_model=SystemInfo)
async def system_info():
    """
    系统信息端点
    """
    upload_limits = UploadLimits(
        max_file_size_mb=settings.performance.max_file_size_mb,
        supported_formats=["pdf"],
        max_concurrent_conversions=settings.performance.max_concurrent_conversions
    )
    
    # 检查服务状态
    service_status = {}
    
    try:
        vllm_healthy = await mineru_client.check_vllm_health()
        service_status["vllm"] = "healthy" if vllm_healthy else "unhealthy"
    except Exception:
        service_status["vllm"] = "error"
    
    try:
        pandoc_available = await pandoc_client.check_pandoc_availability()
        service_status["pandoc"] = "healthy" if pandoc_available else "unhealthy"
    except Exception:
        service_status["pandoc"] = "error"
    
    return SystemInfo(
        api_version=__version__,
        upload_limits=upload_limits,
        available_formats=["md", "txt", "both"],
        service_status=service_status
    )


@router.get("/version")
async def get_version():
    """
    获取API版本信息
    """
    return {
        "version": __version__,
        "name": "pdf2othersAPI",
        "description": "基于FastAPI的PDF转换服务"
    }
