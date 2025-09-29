"""
认证管理API端点
"""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_database_session
from app.services.auth_service import AuthService
from app.auth.permissions import Permission, require_permission, get_permission_checker
from app.schemas.auth_schemas import (
    CreateApiKeyRequest,
    CreateApiKeyResponse,
    UpdateApiKeyRequest,
    ApiKeyResponse,
    ApiKeyListResponse,
    ApiKeyUsageStats,
    ApiKeyUsageLogsResponse,
    AuthSuccessResponse
)


router = APIRouter(prefix="/auth", tags=["认证管理"])


@router.post("/keys", response_model=CreateApiKeyResponse)
@require_permission(Permission.ADMIN_KEYS)
async def create_api_key(
    request: Request,
    key_request: CreateApiKeyRequest,
    db: AsyncSession = Depends(get_database_session)
):
    """创建新的API密钥
    
    需要admin:keys权限
    """
    auth_service = AuthService(db)
    
    try:
        api_key, key_record = await auth_service.create_api_key(key_request)
        
        # 转换为响应模型
        key_response = ApiKeyResponse(
            id=key_record.id,
            name=key_record.name,
            description=key_record.description,
            is_active=key_record.is_active,
            created_at=key_record.created_at,
            updated_at=key_record.updated_at,
            expires_at=key_record.expires_at,
            last_used_at=key_record.last_used_at,
            usage_count=key_record.usage_count,
            rate_limit_per_hour=key_record.rate_limit_per_hour,
            permissions=key_record.get_permissions_list(),
            is_expired=key_record.is_expired,
            is_valid=key_record.is_valid
        )
        
        return CreateApiKeyResponse(
            api_key=api_key,
            key_info=key_response
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail={
                "error": "creation_failed",
                "message": f"创建API密钥失败: {str(e)}"
            }
        )


@router.get("/keys", response_model=ApiKeyListResponse)
@require_permission(Permission.ADMIN_KEYS)
async def list_api_keys(
    request: Request,
    offset: int = Query(0, ge=0, description="偏移量"),
    limit: int = Query(100, ge=1, le=1000, description="限制数量"),
    active_only: bool = Query(False, description="仅显示活跃的密钥"),
    db: AsyncSession = Depends(get_database_session)
):
    """获取API密钥列表
    
    需要admin:keys权限
    """
    auth_service = AuthService(db)
    
    try:
        keys, total = await auth_service.list_api_keys(
            offset=offset,
            limit=limit,
            active_only=active_only
        )
        
        # 转换为响应模型
        key_responses = []
        for key_record in keys:
            key_response = ApiKeyResponse(
                id=key_record.id,
                name=key_record.name,
                description=key_record.description,
                is_active=key_record.is_active,
                created_at=key_record.created_at,
                updated_at=key_record.updated_at,
                expires_at=key_record.expires_at,
                last_used_at=key_record.last_used_at,
                usage_count=key_record.usage_count,
                rate_limit_per_hour=key_record.rate_limit_per_hour,
                permissions=key_record.get_permissions_list(),
                is_expired=key_record.is_expired,
                is_valid=key_record.is_valid
            )
            key_responses.append(key_response)
        
        return ApiKeyListResponse(
            total=total,
            items=key_responses
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail={
                "error": "query_failed",
                "message": f"查询API密钥失败: {str(e)}"
            }
        )


@router.get("/keys/{key_id}", response_model=ApiKeyResponse)
@require_permission(Permission.ADMIN_KEYS)
async def get_api_key(
    request: Request,
    key_id: str,
    db: AsyncSession = Depends(get_database_session)
):
    """获取指定API密钥的详细信息
    
    需要admin:keys权限
    """
    auth_service = AuthService(db)
    
    key_record = await auth_service.get_api_key_by_id(key_id)
    if not key_record:
        raise HTTPException(
            status_code=404,
            detail={
                "error": "key_not_found",
                "message": "API密钥不存在"
            }
        )
    
    return ApiKeyResponse(
        id=key_record.id,
        name=key_record.name,
        description=key_record.description,
        is_active=key_record.is_active,
        created_at=key_record.created_at,
        updated_at=key_record.updated_at,
        expires_at=key_record.expires_at,
        last_used_at=key_record.last_used_at,
        usage_count=key_record.usage_count,
        rate_limit_per_hour=key_record.rate_limit_per_hour,
        permissions=key_record.get_permissions_list(),
        is_expired=key_record.is_expired,
        is_valid=key_record.is_valid
    )


@router.put("/keys/{key_id}", response_model=ApiKeyResponse)
@require_permission(Permission.ADMIN_KEYS)
async def update_api_key(
    request: Request,
    key_id: str,
    update_request: UpdateApiKeyRequest,
    db: AsyncSession = Depends(get_database_session)
):
    """更新API密钥信息
    
    需要admin:keys权限
    """
    auth_service = AuthService(db)
    
    try:
        updated_key = await auth_service.update_api_key(key_id, update_request)
        if not updated_key:
            raise HTTPException(
                status_code=404,
                detail={
                    "error": "key_not_found",
                    "message": "API密钥不存在"
                }
            )
        
        return ApiKeyResponse(
            id=updated_key.id,
            name=updated_key.name,
            description=updated_key.description,
            is_active=updated_key.is_active,
            created_at=updated_key.created_at,
            updated_at=updated_key.updated_at,
            expires_at=updated_key.expires_at,
            last_used_at=updated_key.last_used_at,
            usage_count=updated_key.usage_count,
            rate_limit_per_hour=updated_key.rate_limit_per_hour,
            permissions=updated_key.get_permissions_list(),
            is_expired=updated_key.is_expired,
            is_valid=updated_key.is_valid
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail={
                "error": "update_failed",
                "message": f"更新API密钥失败: {str(e)}"
            }
        )


@router.post("/keys/{key_id}/revoke", response_model=AuthSuccessResponse)
@require_permission(Permission.ADMIN_KEYS)
async def revoke_api_key(
    request: Request,
    key_id: str,
    db: AsyncSession = Depends(get_database_session)
):
    """撤销API密钥（设置为非活跃状态）
    
    需要admin:keys权限
    """
    auth_service = AuthService(db)
    
    success = await auth_service.revoke_api_key(key_id)
    if not success:
        raise HTTPException(
            status_code=404,
            detail={
                "error": "key_not_found",
                "message": "API密钥不存在"
            }
        )
    
    return AuthSuccessResponse(
        message="API密钥已成功撤销"
    )


@router.delete("/keys/{key_id}", response_model=AuthSuccessResponse)
@require_permission(Permission.ADMIN_KEYS)
async def delete_api_key(
    request: Request,
    key_id: str,
    db: AsyncSession = Depends(get_database_session)
):
    """删除API密钥
    
    需要admin:keys权限
    """
    auth_service = AuthService(db)
    
    success = await auth_service.delete_api_key(key_id)
    if not success:
        raise HTTPException(
            status_code=404,
            detail={
                "error": "key_not_found",
                "message": "API密钥不存在"
            }
        )
    
    return AuthSuccessResponse(
        message="API密钥已成功删除"
    )


@router.get("/keys/{key_id}/usage", response_model=ApiKeyUsageStats)
@require_permission(Permission.ADMIN_KEYS)
async def get_api_key_usage_stats(
    request: Request,
    key_id: str,
    db: AsyncSession = Depends(get_database_session)
):
    """获取API密钥使用统计
    
    需要admin:keys权限
    """
    auth_service = AuthService(db)
    
    stats = await auth_service.get_api_key_usage_stats(key_id)
    if not stats:
        raise HTTPException(
            status_code=404,
            detail={
                "error": "key_not_found",
                "message": "API密钥不存在"
            }
        )
    
    return stats


@router.get("/keys/{key_id}/logs", response_model=ApiKeyUsageLogsResponse)
@require_permission(Permission.ADMIN_KEYS)
async def get_api_key_usage_logs(
    request: Request,
    key_id: str,
    offset: int = Query(0, ge=0, description="偏移量"),
    limit: int = Query(100, ge=1, le=1000, description="限制数量"),
    db: AsyncSession = Depends(get_database_session)
):
    """获取API密钥使用日志
    
    需要admin:keys权限
    """
    auth_service = AuthService(db)
    
    try:
        logs, total = await auth_service.get_api_key_usage_logs(
            key_id=key_id,
            offset=offset,
            limit=limit
        )
        
        # 转换为响应模型
        from app.schemas.auth_schemas import ApiKeyUsageLogResponse
        log_responses = [
            ApiKeyUsageLogResponse(
                id=log.id,
                endpoint=log.endpoint,
                method=log.method,
                client_ip=log.client_ip,
                accessed_at=log.accessed_at,
                response_status=log.response_status,
                response_time_ms=log.response_time_ms
            )
            for log in logs
        ]
        
        return ApiKeyUsageLogsResponse(
            total=total,
            items=log_responses
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail={
                "error": "query_failed",
                "message": f"查询使用日志失败: {str(e)}"
            }
        )


@router.get("/permissions", response_model=List[str])
async def get_available_permissions():
    """获取所有可用权限列表
    
    此端点无需认证
    """
    from app.auth.permissions import get_all_permissions
    return get_all_permissions()


@router.get("/me", response_model=ApiKeyResponse)
async def get_current_api_key_info(
    request: Request,
    db: AsyncSession = Depends(get_database_session)
):
    """获取当前API密钥的信息
    
    任何有效的API密钥都可以访问此端点
    """
    # 从请求上下文获取API密钥
    api_key = getattr(request.state, 'api_key', None)
    if not api_key:
        raise HTTPException(
            status_code=401,
            detail={
                "error": "authentication_required",
                "message": "需要有效的API密钥"
            }
        )
    
    return ApiKeyResponse(
        id=api_key.id,
        name=api_key.name,
        description=api_key.description,
        is_active=api_key.is_active,
        created_at=api_key.created_at,
        updated_at=api_key.updated_at,
        expires_at=api_key.expires_at,
        last_used_at=api_key.last_used_at,
        usage_count=api_key.usage_count,
        rate_limit_per_hour=api_key.rate_limit_per_hour,
        permissions=api_key.get_permissions_list(),
        is_expired=api_key.is_expired,
        is_valid=api_key.is_valid
    )