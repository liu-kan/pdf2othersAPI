"""
处理任务数据模型
"""
from datetime import datetime
from enum import Enum
from typing import Optional, Dict, Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, JSON, TypeDecorator
from sqlalchemy.dialects.postgresql import ENUM
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.database import Base


class JobType(str, Enum):
    """任务类型枚举"""
    PDF_TO_MD = "pdf_to_md"
    MD_TO_TXT = "md_to_txt"
    FULL_CONVERSION = "full_conversion"


class JobStatus(str, Enum):
    """任务状态枚举"""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class EnumAsString(TypeDecorator):
    """将枚举值转换为字符串的类型转换器"""
    impl = String
    cache_ok = True
    
    def __init__(self, enum_class, *args, **kwargs):
        self.enum_class = enum_class
        super().__init__(*args, **kwargs)
    
    def process_bind_param(self, value, dialect):
        if value is not None:
            return value.value if hasattr(value, 'value') else str(value)
        return value
    
    def process_result_value(self, value, dialect):
        if value is not None:
            return self.enum_class(value)
        return value


class ProcessingJob(Base):
    """处理任务模型"""
    __tablename__ = "processing_jobs"
    
    # 主键
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    
    # 外键关联文件记录
    file_record_id: Mapped[int] = mapped_column(
        Integer, 
        ForeignKey("file_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    # 任务信息
    job_type: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), 
        nullable=False, 
        default="pending",
        index=True
    )
    
    # 时间信息
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # 错误信息
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # 元数据（JSON格式存储任务相关的额外信息）
    job_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    
    # 时间戳
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), 
        nullable=False, 
        server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), 
        nullable=False, 
        server_default=func.now(),
        onupdate=func.now()
    )
    
    # 关联关系
    file_record: Mapped["FileRecord"] = relationship(
        "FileRecord", 
        back_populates="processing_jobs"
    )
    
    def __repr__(self) -> str:
        return (
            f"<ProcessingJob(id={self.id}, file_record_id={self.file_record_id}, "
            f"job_type={self.job_type}, status={self.status})>"
        )
    
    @property
    def duration_seconds(self) -> Optional[float]:
        """获取任务执行时长（秒）"""
        if self.started_at and self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return None
    
    def is_terminal_status(self) -> bool:
        """检查是否为终止状态"""
        return self.status in [JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED]
    
    def mark_started(self) -> None:
        """标记任务开始"""
        self.status = JobStatus.IN_PROGRESS.value
        self.started_at = datetime.utcnow()
    
    def mark_completed(self, metadata: Optional[Dict[str, Any]] = None) -> None:
        """标记任务完成"""
        self.status = JobStatus.COMPLETED.value
        self.completed_at = datetime.utcnow()
        if metadata:
            self.job_metadata = {**(self.job_metadata or {}), **metadata}
    
    def mark_failed(self, error_message: str, metadata: Optional[Dict[str, Any]] = None) -> None:
        """标记任务失败"""
        self.status = JobStatus.FAILED.value
        self.completed_at = datetime.utcnow()
        self.error_message = error_message
        if metadata:
            self.job_metadata = {**(self.job_metadata or {}), **metadata}