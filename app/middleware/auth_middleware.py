"""
API Key认证中间件
"""
import time
from typing import List, Set

from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.database import get_database_session
from app.services.auth_service import AuthService


class APIKeyAuthMiddleware(BaseHTTPMiddleware):
    """API Key认证中间件"""
    
    def __init__(
        self, 
        app: FastAPI, 
        public_paths: List[str] = None,
        api_key_header: str = "X-API-Key"
    ):
        """初始化认证中间件
        
        Args:
            app: FastAPI应用实例
            public_paths: 公开路径列表（不需要认证）
            api_key_header: API Key请求头名称
        """
        super().__init__(app)
        self.public_paths = set(public_paths or [])
        self.api_key_header = api_key_header
        
        # 默认公开路径
        self.public_paths.update({
            "/",
            "/docs",
            "/redoc", 
            "/openapi.json",
            "/health",
            "/favicon.ico"
        })
    
    async def dispatch(self, request: Request, call_next) -> Response:
        """处理请求
        
        Args:
            request: 请求对象
            call_next: 下一个中间件或路由处理器
            
        Returns:
            Response: 响应对象
        """
        start_time = time.time()
        
        # 检查是否为公开端点
        if self._is_public_endpoint(request.url.path):
            return await call_next(request)
        
        # 提取API Key
        api_key = self._extract_api_key(request)
        if not api_key:
            return self._create_error_response(
                401,
                "authentication_required",
                "API密钥是必需的"
            )
        
        # 验证API Key
        try:
            from app.database import AsyncSessionLocal
            async with AsyncSessionLocal() as db_session:
                auth_service = AuthService(db_session)
                key_record = await auth_service.validate_api_key(api_key)
                
                if not key_record:
                    return self._create_error_response(
                        401,
                        "invalid_api_key", 
                        "无效的API密钥"
                    )
                
                # 检查速率限制
                if not await self._check_rate_limit(auth_service, key_record):
                    return self._create_error_response(
                        429,
                        "rate_limit_exceeded",
                        "API调用频率超出限制"
                    )
                
                # 添加认证信息到请求上下文
                request.state.api_key = key_record
                request.state.auth_service = auth_service
                
                # 处理请求
                response = await call_next(request)
                
                # 记录使用日志
                await self._log_api_usage(
                    auth_service,
                    key_record,
                    request,
                    response,
                    time.time() - start_time
                )
                
                await db_session.commit()
                return response
                
        except Exception as e:
            return self._create_error_response(
                500,
                "authentication_error",
                f"认证过程中发生错误: {str(e)}"
            )
    
    def _is_public_endpoint(self, path: str) -> bool:
        """检查是否为公开端点
        
        Args:
            path: 请求路径
            
        Returns:
            bool: 是否为公开端点
        """
        # 精确匹配
        if path in self.public_paths:
            return True
        
        # 路径前缀匹配（但要排除根路径）
        for public_path in self.public_paths:
            if public_path == "/":
                # 根路径只精确匹配
                continue
            elif public_path.endswith("/") and path.startswith(public_path):
                return True
            elif path.startswith(public_path + "/"):
                return True
        
        return False
    
    def _extract_api_key(self, request: Request) -> str:
        """提取API密钥
        
        Args:
            request: 请求对象
            
        Returns:
            str: API密钥，如果不存在则返回空字符串
        """
        # 从请求头提取
        api_key = request.headers.get(self.api_key_header)
        if api_key:
            return api_key.strip()
        
        # 从查询参数提取（备选方案）
        api_key = request.query_params.get("api_key")
        if api_key:
            return api_key.strip()
        
        # 从Authorization头提取（Bearer token格式）
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            return auth_header[7:].strip()
        
        return ""
    
    async def _check_rate_limit(self, auth_service: AuthService, api_key) -> bool:
        """检查速率限制
        
        Args:
            auth_service: 认证服务
            api_key: API密钥记录
            
        Returns:
            bool: 是否在限制范围内
        """
        if not api_key.rate_limit_per_hour:
            return True
        
        try:
            # 获取最近一小时的使用统计
            stats = await auth_service.get_api_key_usage_stats(api_key.id)
            if not stats:
                return True
            
            return stats.requests_last_hour < api_key.rate_limit_per_hour
        except Exception:
            # 如果统计查询失败，默认允许通过
            return True
    
    async def _log_api_usage(
        self,
        auth_service: AuthService,
        api_key,
        request: Request,
        response: Response,
        response_time: float
    ) -> None:
        """记录API使用情况
        
        Args:
            auth_service: 认证服务
            api_key: API密钥记录
            request: 请求对象
            response: 响应对象
            response_time: 响应时间（秒）
        """
        try:
            client_ip = self._get_client_ip(request)
            response_time_ms = response_time * 1000
            
            await auth_service.log_api_usage(
                api_key=api_key,
                endpoint=request.url.path,
                method=request.method,
                client_ip=client_ip,
                response_status=response.status_code,
                response_time_ms=response_time_ms
            )
        except Exception:
            # 记录日志失败不应该影响正常响应
            pass
    
    def _get_client_ip(self, request: Request) -> str:
        """获取客户端IP地址
        
        Args:
            request: 请求对象
            
        Returns:
            str: 客户端IP地址
        """
        # 检查代理头
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        
        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip.strip()
        
        # 直接连接IP
        if request.client:
            return request.client.host
        
        return "unknown"
    
    def _create_error_response(
        self, 
        status_code: int, 
        error_type: str, 
        message: str
    ) -> JSONResponse:
        """创建错误响应
        
        Args:
            status_code: HTTP状态码
            error_type: 错误类型
            message: 错误消息
            
        Returns:
            JSONResponse: 错误响应
        """
        return JSONResponse(
            status_code=status_code,
            content={
                "error": error_type,
                "message": message,
                "timestamp": time.time()
            }
        )