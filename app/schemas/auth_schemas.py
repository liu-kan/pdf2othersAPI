"""
认证请求和响应的数据结构定义
"""
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict, field_validator


class CreateApiKeyRequest(BaseModel):
    """创建API密钥的请求模型"""
    name: str = Field(..., min_length=1, max_length=100, description="API密钥名称")
    description: Optional[str] = Field(None, max_length=500, description="API密钥描述")
    expires_days: Optional[int] = Field(None, gt=0, le=365, description="过期天数（1-365天）")
    permissions: Optional[List[str]] = Field(default_factory=list, description="权限列表")
    rate_limit_per_hour: Optional[int] = Field(None, gt=0, le=10000, description="每小时速率限制")
    
    @field_validator('name', mode='before')
    @classmethod
    def validate_name(cls, v):
        """验证名称格式"""
        if not v.strip():
            raise ValueError('API密钥名称不能为空')
        return v.strip()
    
    @field_validator('permissions', mode='before')
    @classmethod
    def validate_permissions(cls, v):
        """验证权限格式"""
        if v is None:
            return []
        
        valid_permissions = {
            'convert:pdf', 'status:view', 'files:manage', 'admin:keys', 'admin:*'
        }
        
        for permission in v:
            if permission not in valid_permissions:
                raise ValueError(f'无效的权限: {permission}')
        
        return v


class UpdateApiKeyRequest(BaseModel):
    """更新API密钥的请求模型"""
    name: Optional[str] = Field(None, min_length=1, max_length=100, description="API密钥名称")
    description: Optional[str] = Field(None, max_length=500, description="API密钥描述")
    is_active: Optional[bool] = Field(None, description="是否激活")
    expires_days: Optional[int] = Field(None, gt=0, le=365, description="过期天数（1-365天）")
    permissions: Optional[List[str]] = Field(None, description="权限列表")
    rate_limit_per_hour: Optional[int] = Field(None, gt=0, le=10000, description="每小时速率限制")
    
    @field_validator('name', mode='before')
    @classmethod
    def validate_name(cls, v):
        """验证名称格式"""
        if v is not None and not v.strip():
            raise ValueError('API密钥名称不能为空')
        return v.strip() if v else None
    
    @field_validator('permissions', mode='before')
    @classmethod
    def validate_permissions(cls, v):
        """验证权限格式"""
        if v is None:
            return None
        
        valid_permissions = {
            'convert:pdf', 'status:view', 'files:manage', 'admin:keys', 'admin:*'
        }
        
        for permission in v:
            if permission not in valid_permissions:
                raise ValueError(f'无效的权限: {permission}')
        
        return v


class ApiKeyResponse(BaseModel):
    """API密钥响应模型"""
    id: str = Field(..., description="API密钥ID")
    name: str = Field(..., description="API密钥名称")
    description: Optional[str] = Field(None, description="API密钥描述")
    is_active: bool = Field(..., description="是否激活")
    created_at: datetime = Field(..., description="创建时间")
    updated_at: datetime = Field(..., description="更新时间")
    expires_at: Optional[datetime] = Field(None, description="过期时间")
    last_used_at: Optional[datetime] = Field(None, description="最后使用时间")
    usage_count: int = Field(..., description="使用次数")
    rate_limit_per_hour: Optional[int] = Field(None, description="每小时速率限制")
    permissions: List[str] = Field(default_factory=list, description="权限列表")
    is_expired: bool = Field(..., description="是否过期")
    is_valid: bool = Field(..., description="是否有效")
    
    model_config = ConfigDict(from_attributes=True)


class CreateApiKeyResponse(BaseModel):
    """创建API密钥响应模型"""
    api_key: str = Field(..., description="API密钥（明文，仅在创建时返回）")
    key_info: ApiKeyResponse = Field(..., description="API密钥信息")


class ApiKeyListResponse(BaseModel):
    """API密钥列表响应模型"""
    total: int = Field(..., description="总数量")
    items: List[ApiKeyResponse] = Field(..., description="API密钥列表")


class ApiKeyUsageStats(BaseModel):
    """API密钥使用统计模型"""
    total_requests: int = Field(..., description="总请求数")
    successful_requests: int = Field(..., description="成功请求数")
    failed_requests: int = Field(..., description="失败请求数")
    avg_response_time_ms: float = Field(..., description="平均响应时间（毫秒）")
    requests_last_24h: int = Field(..., description="最近24小时请求数")
    requests_last_hour: int = Field(..., description="最近1小时请求数")
    top_endpoints: List[dict] = Field(default_factory=list, description="热门端点")
    hourly_usage: List[dict] = Field(default_factory=list, description="小时使用量分布")


class ApiKeyUsageLogResponse(BaseModel):
    """API密钥使用日志响应模型"""
    id: int = Field(..., description="日志ID")
    endpoint: str = Field(..., description="请求端点")
    method: str = Field(..., description="请求方法")
    client_ip: str = Field(..., description="客户端IP")
    accessed_at: datetime = Field(..., description="访问时间")
    response_status: int = Field(..., description="响应状态码")
    response_time_ms: float = Field(..., description="响应时间（毫秒）")
    
    model_config = ConfigDict(from_attributes=True)


class ApiKeyUsageLogsResponse(BaseModel):
    """API密钥使用日志列表响应模型"""
    total: int = Field(..., description="总数量")
    items: List[ApiKeyUsageLogResponse] = Field(..., description="使用日志列表")


class AuthErrorResponse(BaseModel):
    """认证错误响应模型"""
    error: str = Field(..., description="错误类型")
    message: str = Field(..., description="错误消息")
    details: Optional[dict] = Field(None, description="错误详情")


class AuthSuccessResponse(BaseModel):
    """认证成功响应模型"""
    message: str = Field(..., description="成功消息")
    data: Optional[dict] = Field(None, description="响应数据")
