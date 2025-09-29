"""
权限管理和验证系统
"""
from enum import Enum
from typing import List, Set
from functools import wraps

from fastapi import HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.api_key import ApiKey


class Permission(str, Enum):
    """权限枚举"""
    # 文件转换权限
    CONVERT_PDF = "convert:pdf"
    
    # 状态查看权限
    VIEW_STATUS = "status:view"
    
    # 文件管理权限
    MANAGE_FILES = "files:manage"
    
    # 管理员权限
    ADMIN_KEYS = "admin:keys"
    ADMIN_ALL = "admin:*"


class PermissionChecker:
    """权限检查器"""
    
    def __init__(self, api_key: ApiKey):
        """初始化权限检查器
        
        Args:
            api_key: API密钥对象
        """
        self.api_key = api_key
        self.permissions = self._parse_permissions()
    
    def _parse_permissions(self) -> Set[str]:
        """解析权限列表"""
        if not self.api_key.permissions:
            return set()
        
        try:
            import json
            permissions = json.loads(self.api_key.permissions)
            return set(permissions) if isinstance(permissions, list) else set()
        except (json.JSONDecodeError, TypeError):
            return set()
    
    def has_permission(self, permission: Permission) -> bool:
        """检查是否具有指定权限
        
        Args:
            permission: 需要检查的权限
            
        Returns:
            bool: 是否具有权限
        """
        # 检查是否有管理员权限
        if Permission.ADMIN_ALL in self.permissions:
            return True
        
        # 检查具体权限
        return permission in self.permissions
    
    def has_any_permission(self, permissions: List[Permission]) -> bool:
        """检查是否具有任一权限
        
        Args:
            permissions: 权限列表
            
        Returns:
            bool: 是否具有任一权限
        """
        # 检查是否有管理员权限
        if Permission.ADMIN_ALL in self.permissions:
            return True
        
        # 检查是否有任一权限
        return any(perm in self.permissions for perm in permissions)
    
    def has_all_permissions(self, permissions: List[Permission]) -> bool:
        """检查是否具有所有权限
        
        Args:
            permissions: 权限列表
            
        Returns:
            bool: 是否具有所有权限
        """
        # 检查是否有管理员权限
        if Permission.ADMIN_ALL in self.permissions:
            return True
        
        # 检查是否有所有权限
        return all(perm in self.permissions for perm in permissions)
    
    def require_permission(self, permission: Permission):
        """权限检查装饰器
        
        Args:
            permission: 必需的权限
            
        Raises:
            HTTPException: 权限不足时抛出403错误
        """
        def decorator(func):
            @wraps(func)
            async def wrapper(*args, **kwargs):
                if not self.has_permission(permission):
                    raise HTTPException(
                        status_code=403,
                        detail={
                            "error": "insufficient_permissions",
                            "message": f"需要权限: {permission.value}",
                            "required_permission": permission.value
                        }
                    )
                return await func(*args, **kwargs)
            return wrapper
        return decorator
    
    def require_any_permission(self, permissions: List[Permission]):
        """任一权限检查装饰器
        
        Args:
            permissions: 权限列表（需要其中任意一个）
            
        Raises:
            HTTPException: 权限不足时抛出403错误
        """
        def decorator(func):
            @wraps(func)
            async def wrapper(*args, **kwargs):
                if not self.has_any_permission(permissions):
                    perm_names = [p.value for p in permissions]
                    raise HTTPException(
                        status_code=403,
                        detail={
                            "error": "insufficient_permissions",
                            "message": f"需要以下权限之一: {', '.join(perm_names)}",
                            "required_permissions": perm_names
                        }
                    )
                return await func(*args, **kwargs)
            return wrapper
        return decorator


def get_permission_checker(request: Request) -> PermissionChecker:
    """从请求上下文获取权限检查器
    
    Args:
        request: FastAPI请求对象
        
    Returns:
        PermissionChecker: 权限检查器
        
    Raises:
        HTTPException: 未找到认证信息时抛出401错误
    """
    api_key = getattr(request.state, 'api_key', None)
    if not api_key:
        raise HTTPException(
            status_code=401,
            detail={
                "error": "authentication_required",
                "message": "需要有效的API密钥"
            }
        )
    
    return PermissionChecker(api_key)


def require_permission(permission: Permission):
    """权限检查装饰器工厂
    
    Args:
        permission: 必需的权限
        
    Returns:
        装饰器函数
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(request: Request, *args, **kwargs):
            checker = get_permission_checker(request)
            if not checker.has_permission(permission):
                raise HTTPException(
                    status_code=403,
                    detail={
                        "error": "insufficient_permissions",
                        "message": f"需要权限: {permission.value}",
                        "required_permission": permission.value
                    }
                )
            return await func(request, *args, **kwargs)
        return wrapper
    return decorator


def require_any_permission(permissions: List[Permission]):
    """任一权限检查装饰器工厂
    
    Args:
        permissions: 权限列表（需要其中任意一个）
        
    Returns:
        装饰器函数
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(request: Request, *args, **kwargs):
            checker = get_permission_checker(request)
            if not checker.has_any_permission(permissions):
                perm_names = [p.value for p in permissions]
                raise HTTPException(
                    status_code=403,
                    detail={
                        "error": "insufficient_permissions",
                        "message": f"需要以下权限之一: {', '.join(perm_names)}",
                        "required_permissions": perm_names
                    }
                )
            return await func(request, *args, **kwargs)
        return wrapper
    return decorator


def get_all_permissions() -> List[str]:
    """获取所有可用权限列表
    
    Returns:
        List[str]: 权限字符串列表
    """
    return [permission.value for permission in Permission]


def validate_permissions(permissions: List[str]) -> bool:
    """验证权限列表的有效性
    
    Args:
        permissions: 权限字符串列表
        
    Returns:
        bool: 是否所有权限都有效
    """
    valid_permissions = set(get_all_permissions())
    return all(perm in valid_permissions for perm in permissions)


def normalize_permissions(permissions: List[str]) -> List[str]:
    """标准化权限列表（去重、排序、过滤无效权限）
    
    Args:
        permissions: 原始权限列表
        
    Returns:
        List[str]: 标准化后的权限列表
    """
    valid_permissions = set(get_all_permissions())
    normalized = list(set(perm for perm in permissions if perm in valid_permissions))
    return sorted(normalized)