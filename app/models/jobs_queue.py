"""
任务队列数据模型
"""
from datetime import datetime, UTC
from typing import Optional

from sqlalchemy import DateTime, Integer, String, Index, Boolean
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.database import Base


class JobsQueue(Base):
    """任务队列模型"""
    __tablename__ = "jobs_queue"
    
    # 主键
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    
    # 文件标识
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    collision_id: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    
    # 任务信息
    job_type: Mapped[str] = mapped_column(String(50), nullable=False)
    
    # 优先级（数值越小优先级越高）
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    
    # 任务状态
    is_processed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    
    # 时间戳
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), 
        nullable=False, 
        server_default=func.now(),
        index=True
    )
    processed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), 
        nullable=True
    )
    
    # 创建索引
    __table_args__ = (
        Index('idx_queue_file_hash_collision', 'file_hash', 'collision_id'),
        Index('idx_queue_priority_created', 'priority', 'created_at'),
        Index('idx_queue_not_processed', 'is_processed', 'priority', 'created_at'),
    )
    
    def __repr__(self) -> str:
        return (
            f"<JobsQueue(id={self.id}, file_hash='{self.file_hash[:8]}...', "
            f"collision_id={self.collision_id}, job_type={self.job_type}, "
            f"priority={self.priority}, is_processed={self.is_processed})>"
        )
    
    def mark_processed(self) -> None:
        """标记任务为已处理"""
        self.is_processed = True
        self.processed_at = datetime.now(UTC)
