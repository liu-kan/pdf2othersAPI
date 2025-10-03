"""
异步任务相关的Schema定义
"""
from datetime import datetime
from enum import Enum
from typing import Optional, Dict, Any, List

from pydantic import BaseModel, Field, ConfigDict


class TaskStatus(str, Enum):
    """任务状态枚举"""
    ACCEPTED = "accepted"
    EXISTING_PENDING = "existing_pending"
    EXISTING_COMPLETED = "existing_completed"
    COLLISION_RESOLVED = "collision_resolved"


class JobStatus(str, Enum):
    """作业状态枚举"""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class SubmitResponse(BaseModel):
    """任务提交响应"""
    status: TaskStatus
    file_hash: str
    collision_id: int
    check_interval_seconds: int
    message: str
    task_id: str
    created_at: datetime


class ProgressInfo(BaseModel):
    """进度信息"""
    current_step: str
    total_steps: int
    completed_steps: int
    percentage: float = Field(ge=0, le=100)


class ConversionResults(BaseModel):
    """转换结果"""
    markdown: Optional[Dict[str, Any]] = None
    txt: Optional[Dict[str, Any]] = None
    images: List[Dict[str, Any]] = Field(default_factory=list)


class StatusResponse(BaseModel):
    """状态查询响应"""
    status: JobStatus
    file_hash: str
    collision_id: int
    check_interval_seconds: int
    progress: Optional[ProgressInfo] = None
    results: Optional[ConversionResults] = None
    error_message: Optional[str] = None
    estimated_completion: Optional[datetime] = None
    task_id: Optional[str] = None
    created_at: Optional[datetime] = None


class TaskSubmitRequest(BaseModel):
    """任务提交请求（仅用于验证）"""
    output_format: str = Field(default="both", description="输出格式: md, txt, both")
    
    model_config = ConfigDict(extra="forbid")  # 禁止额外字段
