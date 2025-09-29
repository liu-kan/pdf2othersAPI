"""
错误处理中间件
"""
import traceback
from typing import Union

import structlog
from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.schemas import APIError


logger = structlog.get_logger(__name__)


class ErrorHandlingMiddleware(BaseHTTPMiddleware):
    """全局错误处理中间件"""
    
    async def dispatch(self, request: Request, call_next):
        try:
            response = await call_next(request)
            return response
        except HTTPException as e:
            # FastAPI HTTP异常
            return await self._handle_http_exception(request, e)
        except ValueError as e:
            # 值错误（通常是验证错误）
            return await self._handle_validation_error(request, e)
        except FileNotFoundError as e:
            # 文件未找到错误
            return await self._handle_file_not_found_error(request, e)
        except PermissionError as e:
            # 权限错误
            return await self._handle_permission_error(request, e)
        except Exception as e:
            # 未知错误
            return await self._handle_unknown_error(request, e)
    
    async def _handle_http_exception(self, request: Request, exc: HTTPException) -> JSONResponse:
        """处理HTTP异常"""
        request_id = getattr(request.state, 'request_id', 'unknown')
        
        logger.warning(
            "HTTP exception occurred",
            request_id=request_id,
            status_code=exc.status_code,
            detail=exc.detail,
            url=str(request.url)
        )
        
        error_response = APIError(
            error_code=f"HTTP_{exc.status_code}",
            error_message=str(exc.detail),
            request_id=request_id
        )
        
        return JSONResponse(
            status_code=exc.status_code,
            content=error_response.dict(),
            headers=getattr(exc, 'headers', None)
        )
    
    async def _handle_validation_error(self, request: Request, exc: ValueError) -> JSONResponse:
        """处理验证错误"""
        request_id = getattr(request.state, 'request_id', 'unknown')
        
        logger.warning(
            "Validation error occurred",
            request_id=request_id,
            error=str(exc),
            url=str(request.url)
        )
        
        error_response = APIError(
            error_code="VALIDATION_ERROR",
            error_message=str(exc),
            request_id=request_id
        )
        
        return JSONResponse(
            status_code=400,
            content=error_response.dict()
        )
    
    async def _handle_file_not_found_error(self, request: Request, exc: FileNotFoundError) -> JSONResponse:
        """处理文件未找到错误"""
        request_id = getattr(request.state, 'request_id', 'unknown')
        
        logger.warning(
            "File not found error occurred",
            request_id=request_id,
            error=str(exc),
            url=str(request.url)
        )
        
        error_response = APIError(
            error_code="FILE_NOT_FOUND",
            error_message="Requested file or resource not found",
            request_id=request_id
        )
        
        return JSONResponse(
            status_code=404,
            content=error_response.dict()
        )
    
    async def _handle_permission_error(self, request: Request, exc: PermissionError) -> JSONResponse:
        """处理权限错误"""
        request_id = getattr(request.state, 'request_id', 'unknown')
        
        logger.warning(
            "Permission error occurred",
            request_id=request_id,
            error=str(exc),
            url=str(request.url)
        )
        
        error_response = APIError(
            error_code="PERMISSION_DENIED",
            error_message="Insufficient permissions to access this resource",
            request_id=request_id
        )
        
        return JSONResponse(
            status_code=403,
            content=error_response.dict()
        )
    
    async def _handle_unknown_error(self, request: Request, exc: Exception) -> JSONResponse:
        """处理未知错误"""
        request_id = getattr(request.state, 'request_id', 'unknown')
        
        # 记录详细的错误信息
        logger.error(
            "Unexpected error occurred",
            request_id=request_id,
            error_type=type(exc).__name__,
            error=str(exc),
            url=str(request.url),
            traceback=traceback.format_exc()
        )
        
        error_response = APIError(
            error_code="INTERNAL_SERVER_ERROR",
            error_message="An unexpected error occurred. Please try again later.",
            request_id=request_id
        )
        
        return JSONResponse(
            status_code=500,
            content=error_response.dict()
        )


class RateLimitMiddleware(BaseHTTPMiddleware):
    """简单的速率限制中间件"""
    
    def __init__(self, app, max_requests: int = 100, window_seconds: int = 60):
        super().__init__(app)
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.request_counts = {}  # 简单的内存存储，生产环境应使用Redis
    
    async def dispatch(self, request: Request, call_next):
        client_ip = self._get_client_ip(request)
        
        # 简单的滑动窗口实现
        import time
        current_time = int(time.time())
        window_start = current_time - self.window_seconds
        
        # 清理过期的记录
        self.request_counts = {
            ip: [(timestamp, count) for timestamp, count in requests 
                 if timestamp > window_start]
            for ip, requests in self.request_counts.items()
        }
        
        # 检查当前IP的请求数
        ip_requests = self.request_counts.get(client_ip, [])
        total_requests = sum(count for _, count in ip_requests)
        
        if total_requests >= self.max_requests:
            logger.warning(
                "Rate limit exceeded",
                client_ip=client_ip,
                total_requests=total_requests,
                max_requests=self.max_requests,
                url=str(request.url)
            )
            
            error_response = APIError(
                error_code="RATE_LIMIT_EXCEEDED",
                error_message=f"Rate limit exceeded. Maximum {self.max_requests} requests per {self.window_seconds} seconds."
            )
            
            return JSONResponse(
                status_code=429,
                content=error_response.dict(),
                headers={
                    "Retry-After": str(self.window_seconds),
                    "X-RateLimit-Limit": str(self.max_requests),
                    "X-RateLimit-Window": str(self.window_seconds)
                }
            )
        
        # 记录当前请求
        if client_ip not in self.request_counts:
            self.request_counts[client_ip] = []
        self.request_counts[client_ip].append((current_time, 1))
        
        return await call_next(request)
    
    def _get_client_ip(self, request: Request) -> str:
        """获取客户端IP地址"""
        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        
        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return real_ip
        
        if request.client:
            return request.client.host
        
        return "unknown"