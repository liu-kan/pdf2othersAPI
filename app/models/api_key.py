"""
API密钥数据模型
"""
from datetime import datetime
from typing import Optional, List

from sqlalchemy import Boolean, DateTime, Integer, String, Text, Float, Index, BigInteger, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.database import Base


class ApiKey(Base):
    """API密钥模型"""
    __tablename__ = "api_keys"
    
    # 主键 - 使用UUID字符串
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    
    # 基本信息
    name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    key_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # 状态控制
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    
    # 时间字段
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
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), 
        nullable=True,
        index=True
    )
    last_used_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), 
        nullable=True
    )
    
    # 使用统计
    usage_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rate_limit_per_hour: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    # 权限控制（JSON字符串格式）
    permissions: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # 关联关系
    usage_logs: Mapped[List["ApiKeyUsageLog"]] = relationship(
        "ApiKeyUsageLog",
        back_populates="api_key",
        cascade="all, delete-orphan"
    )
    
    def __repr__(self) -> str:
        return (
            f"<ApiKey(id='{self.id}', name='{self.name}', "
            f"is_active={self.is_active}, usage_count={self.usage_count})>"
        )
    
    @property
    def is_expired(self) -> bool:
        """检查密钥是否已过期"""
        if self.expires_at is None:
            return False
        
        from datetime import timezone
        # 确保两个时间都有时区信息
        now = datetime.now(timezone.utc)
        if self.expires_at.tzinfo is None:
            # 如果数据库中的时间没有时区，假设为UTC
            expires_at = self.expires_at.replace(tzinfo=timezone.utc)
        else:
            expires_at = self.expires_at
            
        return now > expires_at
    
    @property
    def is_valid(self) -> bool:
        """检查密钥是否有效（活跃且未过期）"""
        return self.is_active and not self.is_expired
    
    def get_permissions_list(self) -> List[str]:
        """获取权限列表"""
        if not self.permissions:
            return []
        try:
            import json
            return json.loads(self.permissions)
        except (json.JSONDecodeError, TypeError):
            return []
    
    def set_permissions_list(self, permissions: List[str]) -> None:
        """设置权限列表"""
        import json
        self.permissions = json.dumps(permissions) if permissions else None
    
    def increment_usage(self) -> None:
        """增加使用次数"""
        self.usage_count += 1
        self.last_used_at = datetime.utcnow()


class ApiKeyUsageLog(Base):
    """API密钥使用日志模型"""
    __tablename__ = "api_key_usage_logs"
    
    # 主键
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True
    )
    
    # 外键关联API密钥
    api_key_id: Mapped[str] = mapped_column(
        String(36), 
        ForeignKey("api_keys.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    # 请求信息
    endpoint: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    method: Mapped[str] = mapped_column(String(10), nullable=False)
    client_ip: Mapped[str] = mapped_column(String(45), nullable=False, index=True)
    
    # 时间信息
    accessed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), 
        nullable=False, 
        server_default=func.now(),
        index=True
    )
    
    # 响应信息
    response_status: Mapped[int] = mapped_column(Integer, nullable=False)
    response_time_ms: Mapped[float] = mapped_column(Float, nullable=False)
    
    # 关联关系
    api_key: Mapped["ApiKey"] = relationship(
        "ApiKey", 
        back_populates="usage_logs"
    )
    
    def __repr__(self) -> str:
        return (
            f"<ApiKeyUsageLog(id={self.id}, api_key_id='{self.api_key_id}', "
            f"endpoint='{self.endpoint}', status={self.response_status})>"
        )


# 创建复合索引
ApiKey.__table_args__ = (
    Index('idx_api_keys_name_active', 'name', 'is_active'),
    Index('idx_api_keys_expires_active', 'expires_at', 'is_active'),
)

ApiKeyUsageLog.__table_args__ = (
    Index('idx_usage_logs_api_key_time', 'api_key_id', 'accessed_at'),
    Index('idx_usage_logs_endpoint_time', 'endpoint', 'accessed_at'),
    Index('idx_usage_logs_ip_time', 'client_ip', 'accessed_at'),
    {
        "sqlite_autoincrement": True
    }
)