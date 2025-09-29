"""
文件记录数据模型
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Integer, String, Text, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.database import Base


class FileRecord(Base):
    """文件记录模型"""
    __tablename__ = "file_records"
    
    # 主键
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    
    # 哈希值
    blake3_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    
    # 文件信息
    file_size_kb: Mapped[int] = mapped_column(Integer, nullable=False)
    original_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    
    # 碰撞处理
    collision_id: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    
    # 处理状态
    is_processed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    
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
    processing_jobs: Mapped[list["ProcessingJob"]] = relationship(
        "ProcessingJob",
        back_populates="file_record",
        cascade="all, delete-orphan"
    )
    
    # 创建复合索引
    __table_args__ = (
        Index('idx_blake3_collision', 'blake3_hash', 'collision_id'),
        Index('idx_blake3_sha256_size', 'blake3_hash', 'sha256_hash', 'file_size_kb'),
        Index('idx_created_at', 'created_at'),
        Index('idx_is_processed', 'is_processed'),
    )
    
    def __repr__(self) -> str:
        return (
            f"<FileRecord(id={self.id}, blake3_hash='{self.blake3_hash[:8]}...', "
            f"collision_id={self.collision_id}, is_processed={self.is_processed})>"
        )
    
    @property
    def file_id(self) -> str:
        """获取文件ID（blake3_hash + collision_id）"""
        return f"{self.blake3_hash}_{self.collision_id}"
    
    @property
    def storage_path_prefix(self) -> str:
        """获取存储路径前缀"""
        return f"{self.blake3_hash}/{self.collision_id}"