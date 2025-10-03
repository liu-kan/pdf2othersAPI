"""
认证服务模块
"""
import uuid
import hashlib
import secrets
from datetime import datetime, timedelta, UTC
from typing import Optional, Tuple, Dict, Any, List

import bcrypt
from sqlalchemy import select, func, and_, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.api_key import ApiKey, ApiKeyUsageLog
from app.schemas.auth_schemas import (
    CreateApiKeyRequest, 
    UpdateApiKeyRequest, 
    ApiKeyResponse,
    ApiKeyUsageStats,
    ApiKeyUsageLogResponse
)
from app.auth.permissions import normalize_permissions, get_all_permissions


class AuthService:
    """认证服务"""
    
    def __init__(self, db_session: AsyncSession):
        """初始化认证服务
        
        Args:
            db_session: 数据库会话
        """
        self.db = db_session
    
    async def create_api_key(
        self, 
        request: CreateApiKeyRequest
    ) -> Tuple[str, ApiKey]:
        """创建新的API密钥
        
        Args:
            request: 创建请求
            
        Returns:
            Tuple[str, ApiKey]: (明文密钥, 密钥记录)
        """
        # 生成随机API密钥
        api_key = self._generate_api_key()
        key_hash = self._hash_api_key(api_key)
        
        # 计算过期时间
        expires_at = None
        if request.expires_days:
            expires_at = datetime.now(UTC) + timedelta(days=request.expires_days)
        
        # 标准化权限
        permissions = normalize_permissions(request.permissions or [])
        
        # 创建数据库记录
        db_key = ApiKey(
            id=str(uuid.uuid4()),
            name=request.name,
            key_hash=key_hash,
            description=request.description,
            expires_at=expires_at,
            permissions=self._serialize_permissions(permissions),
            rate_limit_per_hour=request.rate_limit_per_hour
        )
        
        self.db.add(db_key)
        await self.db.flush()
        await self.db.refresh(db_key)
        
        return api_key, db_key

    async def create_fixed_api_key(
        self, 
        plain_key: str,
        request: CreateApiKeyRequest
    ) -> Tuple[str, ApiKey]:
        """创建指定明文的API密钥（用于演示和测试）
        
        Args:
            plain_key: 指定的明文密钥
            request: 创建请求
            
        Returns:
            Tuple[str, ApiKey]: (明文密钥, 密钥记录)
        """
        key_hash = self._hash_api_key(plain_key)
        
        # 计算过期时间
        expires_at = None
        if request.expires_days:
            expires_at = datetime.now(UTC) + timedelta(days=request.expires_days)
        
        # 标准化权限
        permissions = normalize_permissions(request.permissions or [])
        
        # 创建数据库记录
        db_key = ApiKey(
            id=str(uuid.uuid4()),
            name=request.name,
            key_hash=key_hash,
            description=request.description,
            expires_at=expires_at,
            permissions=self._serialize_permissions(permissions),
            rate_limit_per_hour=request.rate_limit_per_hour
        )
        
        self.db.add(db_key)
        await self.db.flush()
        await self.db.refresh(db_key)
        
        return plain_key, db_key
    
    async def validate_api_key(self, api_key: str) -> Optional[ApiKey]:
        """验证API密钥
        
        Args:
            api_key: 明文API密钥
            
        Returns:
            Optional[ApiKey]: 密钥记录，如果无效则返回None
        """
        # 获取所有活跃的API密钥
        stmt = select(ApiKey).where(ApiKey.is_active == True)
        result = await self.db.execute(stmt)
        active_keys = result.scalars().all()
        
        # 逐个验证密钥哈希
        for key_record in active_keys:
            try:
                if bcrypt.checkpw(api_key.encode('utf-8'), key_record.key_hash.encode('utf-8')):
                    # 检查是否过期
                    if key_record.is_expired:
                        return None
                    return key_record
            except Exception:
                # 如果哈希验证失败，继续下一个
                continue
        
        return None
    
    async def get_api_key_by_id(self, key_id: str) -> Optional[ApiKey]:
        """根据ID获取API密钥
        
        Args:
            key_id: 密钥ID
            
        Returns:
            Optional[ApiKey]: 密钥记录
        """
        stmt = select(ApiKey).where(ApiKey.id == key_id)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def list_api_keys(
        self, 
        offset: int = 0, 
        limit: int = 100,
        active_only: bool = False
    ) -> Tuple[List[ApiKey], int]:
        """获取API密钥列表
        
        Args:
            offset: 偏移量
            limit: 限制数量
            active_only: 仅显示活跃的密钥
            
        Returns:
            Tuple[List[ApiKey], int]: (密钥列表, 总数量)
        """
        # 构建查询条件
        conditions = []
        if active_only:
            conditions.append(ApiKey.is_active == True)
        
        # 查询总数
        count_stmt = select(func.count(ApiKey.id))
        if conditions:
            count_stmt = count_stmt.where(and_(*conditions))
        
        count_result = await self.db.execute(count_stmt)
        total = count_result.scalar()
        
        # 查询数据
        stmt = select(ApiKey).order_by(desc(ApiKey.created_at))
        if conditions:
            stmt = stmt.where(and_(*conditions))
        
        stmt = stmt.offset(offset).limit(limit)
        result = await self.db.execute(stmt)
        keys = result.scalars().all()
        
        return list(keys), total
    
    async def update_api_key(
        self, 
        key_id: str, 
        request: UpdateApiKeyRequest
    ) -> Optional[ApiKey]:
        """更新API密钥
        
        Args:
            key_id: 密钥ID
            request: 更新请求
            
        Returns:
            Optional[ApiKey]: 更新后的密钥记录
        """
        stmt = select(ApiKey).where(ApiKey.id == key_id)
        result = await self.db.execute(stmt)
        db_key = result.scalar_one_or_none()
        
        if not db_key:
            return None
        
        # 更新字段
        if request.name is not None:
            db_key.name = request.name
        
        if request.description is not None:
            db_key.description = request.description
        
        if request.is_active is not None:
            db_key.is_active = request.is_active
        
        if request.expires_days is not None:
            db_key.expires_at = datetime.now(UTC) + timedelta(days=request.expires_days)
        
        if request.permissions is not None:
            permissions = normalize_permissions(request.permissions)
            db_key.permissions = self._serialize_permissions(permissions)
        
        if request.rate_limit_per_hour is not None:
            db_key.rate_limit_per_hour = request.rate_limit_per_hour
        
        await self.db.flush()
        await self.db.refresh(db_key)
        
        return db_key
    
    async def revoke_api_key(self, key_id: str) -> bool:
        """撤销API密钥
        
        Args:
            key_id: 密钥ID
            
        Returns:
            bool: 是否成功撤销
        """
        stmt = select(ApiKey).where(ApiKey.id == key_id)
        result = await self.db.execute(stmt)
        db_key = result.scalar_one_or_none()
        
        if not db_key:
            return False
        
        db_key.is_active = False
        await self.db.flush()
        
        return True
    
    async def delete_api_key(self, key_id: str) -> bool:
        """删除API密钥
        
        Args:
            key_id: 密钥ID
            
        Returns:
            bool: 是否成功删除
        """
        stmt = select(ApiKey).where(ApiKey.id == key_id)
        result = await self.db.execute(stmt)
        db_key = result.scalar_one_or_none()
        
        if not db_key:
            return False
        
        await self.db.delete(db_key)
        await self.db.flush()
        
        return True
    
    async def log_api_usage(
        self,
        api_key: ApiKey,
        endpoint: str,
        method: str,
        client_ip: str,
        response_status: int,
        response_time_ms: float
    ) -> None:
        """记录API使用日志
        
        Args:
            api_key: API密钥对象
            endpoint: 请求端点
            method: 请求方法
            client_ip: 客户端IP
            response_status: 响应状态码
            response_time_ms: 响应时间（毫秒）
        """
        # 记录使用日志
        log_entry = ApiKeyUsageLog(
            api_key_id=api_key.id,
            endpoint=endpoint,
            method=method,
            client_ip=client_ip,
            response_status=response_status,
            response_time_ms=response_time_ms
        )
        
        self.db.add(log_entry)
        
        # 更新API密钥使用统计
        api_key.increment_usage()
        
        await self.db.flush()
    
    async def get_api_key_usage_stats(self, key_id: str) -> Optional[ApiKeyUsageStats]:
        """获取API密钥使用统计
        
        Args:
            key_id: 密钥ID
            
        Returns:
            Optional[ApiKeyUsageStats]: 使用统计
        """
        # 检查密钥是否存在
        key_stmt = select(ApiKey).where(ApiKey.id == key_id)
        key_result = await self.db.execute(key_stmt)
        api_key = key_result.scalar_one_or_none()
        
        if not api_key:
            return None
        
        # 基础统计
        total_requests = api_key.usage_count
        
        # 成功和失败请求统计
        success_stmt = select(func.count(ApiKeyUsageLog.id)).where(
            and_(
                ApiKeyUsageLog.api_key_id == key_id,
                ApiKeyUsageLog.response_status < 400
            )
        )
        success_result = await self.db.execute(success_stmt)
        successful_requests = success_result.scalar() or 0
        
        failed_requests = max(0, total_requests - successful_requests)
        
        # 平均响应时间
        avg_time_stmt = select(func.avg(ApiKeyUsageLog.response_time_ms)).where(
            ApiKeyUsageLog.api_key_id == key_id
        )
        avg_time_result = await self.db.execute(avg_time_stmt)
        avg_response_time_ms = avg_time_result.scalar() or 0.0
        
        # 最近24小时请求数
        day_ago = datetime.now(UTC) - timedelta(days=1)
        day_stmt = select(func.count(ApiKeyUsageLog.id)).where(
            and_(
                ApiKeyUsageLog.api_key_id == key_id,
                ApiKeyUsageLog.accessed_at >= day_ago
            )
        )
        day_result = await self.db.execute(day_stmt)
        requests_last_24h = day_result.scalar() or 0
        
        # 最近1小时请求数
        hour_ago = datetime.now(UTC) - timedelta(hours=1)
        hour_stmt = select(func.count(ApiKeyUsageLog.id)).where(
            and_(
                ApiKeyUsageLog.api_key_id == key_id,
                ApiKeyUsageLog.accessed_at >= hour_ago
            )
        )
        hour_result = await self.db.execute(hour_stmt)
        requests_last_hour = hour_result.scalar() or 0
        
        return ApiKeyUsageStats(
            total_requests=total_requests,
            successful_requests=successful_requests,
            failed_requests=failed_requests,
            avg_response_time_ms=float(avg_response_time_ms),
            requests_last_24h=requests_last_24h,
            requests_last_hour=requests_last_hour,
            top_endpoints=[],  # TODO: 实现热门端点统计
            hourly_usage=[]    # TODO: 实现小时使用量分布
        )
    
    async def get_api_key_usage_logs(
        self,
        key_id: str,
        offset: int = 0,
        limit: int = 100
    ) -> Tuple[List[ApiKeyUsageLog], int]:
        """获取API密钥使用日志
        
        Args:
            key_id: 密钥ID
            offset: 偏移量
            limit: 限制数量
            
        Returns:
            Tuple[List[ApiKeyUsageLog], int]: (日志列表, 总数量)
        """
        # 查询总数
        count_stmt = select(func.count(ApiKeyUsageLog.id)).where(
            ApiKeyUsageLog.api_key_id == key_id
        )
        count_result = await self.db.execute(count_stmt)
        total = count_result.scalar() or 0
        
        # 查询数据
        stmt = select(ApiKeyUsageLog).where(
            ApiKeyUsageLog.api_key_id == key_id
        ).order_by(desc(ApiKeyUsageLog.accessed_at)).offset(offset).limit(limit)
        
        result = await self.db.execute(stmt)
        logs = result.scalars().all()
        
        return list(logs), total
    
    def _generate_api_key(self, length: int = 32) -> str:
        """生成随机API密钥
        
        Args:
            length: 密钥长度
            
        Returns:
            str: Base64编码的随机密钥
        """
        import base64
        random_bytes = secrets.token_bytes(length)
        return base64.b64encode(random_bytes).decode('utf-8').rstrip('=')
    
    def _hash_api_key(self, api_key: str) -> str:
        """哈希API密钥
        
        Args:
            api_key: 明文API密钥
            
        Returns:
            str: 哈希后的密钥
        """
        salt = bcrypt.gensalt()
        hashed = bcrypt.hashpw(api_key.encode('utf-8'), salt)
        return hashed.decode('utf-8')
    
    def _verify_api_key(self, api_key: str, key_hash: str) -> bool:
        """验证API密钥
        
        Args:
            api_key: 明文API密钥
            key_hash: 存储的哈希值
            
        Returns:
            bool: 是否匹配
        """
        return bcrypt.checkpw(api_key.encode('utf-8'), key_hash.encode('utf-8'))
    
    def _serialize_permissions(self, permissions: List[str]) -> Optional[str]:
        """序列化权限列表
        
        Args:
            permissions: 权限列表
            
        Returns:
            Optional[str]: JSON字符串
        """
        if not permissions:
            return None
        
        import json
        return json.dumps(permissions)
    
    def _deserialize_permissions(self, permissions_json: Optional[str]) -> List[str]:
        """反序列化权限列表
        
        Args:
            permissions_json: JSON字符串
            
        Returns:
            List[str]: 权限列表
        """
        if not permissions_json:
            return []
        
        try:
            import json
            permissions = json.loads(permissions_json)
            return permissions if isinstance(permissions, list) else []
        except (json.JSONDecodeError, TypeError):
            return []
