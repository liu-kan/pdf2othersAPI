"""
转换请求相关的Pydantic模式
"""
from enum import Enum
from functools import partial
from typing import Optional, Dict, Any, List
from datetime import datetime, UTC

from pydantic import BaseModel, Field, ConfigDict, field_validator

utc_now = partial(datetime.now, UTC)


class OutputFormat(str, Enum):
    """输出格式枚举"""
    MARKDOWN = "md"
    TEXT = "txt"
    BOTH = "both"


class ConvertRequest(BaseModel):
    """转换请求模式"""
    output_format: OutputFormat = Field(default=OutputFormat.BOTH, description="输出格式")
    
    model_config = ConfigDict(use_enum_values=True)


class FileInfo(BaseModel):
    """文件信息模式"""
    filename: str = Field(..., description="文件名")
    url: str = Field(..., description="下载URL")
    size: int = Field(..., description="文件大小（字节）")


class ConvertResult(BaseModel):
    """单个转换结果"""
    url: str = Field(..., description="下载URL")
    size: int = Field(..., description="文件大小（字节）")


class ConvertResponse(BaseModel):
    """转换响应模式"""
    status: str = Field(default="success", description="状态")
    task_id: str = Field(..., description="任务ID")
    file_hash: str = Field(..., description="文件哈希值")
    collision_id: int = Field(..., description="碰撞ID")
    results: Dict[str, ConvertResult] = Field(default_factory=dict, description="转换结果")
    images: List[FileInfo] = Field(default_factory=list, description="图片文件列表")
    processing_time: Optional[float] = Field(None, description="处理时间（秒）")
    created_at: datetime = Field(default_factory=utc_now, description="创建时间")
    
    @field_validator('status')
    @classmethod
    def validate_status(cls, v):
        """验证状态值"""
        valid_statuses = ["success", "error", "processing"]
        if v not in valid_statuses:
            raise ValueError(f"Status must be one of: {valid_statuses}")
        return v


class ConvertErrorResponse(BaseModel):
    """转换错误响应模式"""
    status: str = Field(default="error", description="状态")
    error_code: str = Field(..., description="错误代码")
    error_message: str = Field(..., description="错误消息")
    details: Optional[Dict[str, Any]] = Field(None, description="错误详情")
    created_at: datetime = Field(default_factory=utc_now, description="创建时间")


class TaskStatus(str, Enum):
    """任务状态枚举"""
    PENDING = "pending"
    PROCESSING = "processing" 
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskStatusResponse(BaseModel):
    """任务状态响应模式"""
    task_id: str = Field(..., description="任务ID")
    status: TaskStatus = Field(..., description="任务状态")
    progress: int = Field(default=0, ge=0, le=100, description="进度百分比")
    current_step: Optional[str] = Field(None, description="当前步骤")
    error_message: Optional[str] = Field(None, description="错误消息")
    estimated_completion: Optional[datetime] = Field(None, description="预计完成时间")
    results: Optional[Dict[str, ConvertResult]] = Field(None, description="转换结果（如果完成）")
    
    model_config = ConfigDict(use_enum_values=True)


class HealthCheckResponse(BaseModel):
    """健康检查响应模式"""
    status: str = Field(default="healthy", description="服务状态")
    timestamp: datetime = Field(default_factory=utc_now, description="检查时间")
    version: str = Field(..., description="API版本")
    dependencies: Dict[str, bool] = Field(default_factory=dict, description="依赖服务状态")
    
    @field_validator('status')
    @classmethod
    def validate_status(cls, v):
        """验证状态值"""
        valid_statuses = ["healthy", "unhealthy", "degraded"]
        if v not in valid_statuses:
            raise ValueError(f"Status must be one of: {valid_statuses}")
        return v


class UploadLimits(BaseModel):
    """上传限制信息"""
    max_file_size_mb: int = Field(..., description="最大文件大小（MB）")
    supported_formats: List[str] = Field(..., description="支持的文件格式")
    max_concurrent_conversions: int = Field(..., description="最大并发转换数")


class SystemInfo(BaseModel):
    """系统信息响应"""
    api_version: str = Field(..., description="API版本")
    upload_limits: UploadLimits = Field(..., description="上传限制")
    available_formats: List[str] = Field(..., description="可用输出格式")
    service_status: Dict[str, str] = Field(..., description="服务状态")


class ValidationError(BaseModel):
    """验证错误模式"""
    field: str = Field(..., description="字段名")
    message: str = Field(..., description="错误消息")
    value: Any = Field(None, description="无效值")


class APIError(BaseModel):
    """API错误响应模式"""
    error_code: str = Field(..., description="错误代码")
    error_message: str = Field(..., description="错误消息")
    validation_errors: Optional[List[ValidationError]] = Field(None, description="验证错误列表")
    timestamp: datetime = Field(default_factory=utc_now, description="错误时间")
    request_id: Optional[str] = Field(None, description="请求ID")
