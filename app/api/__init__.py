"""
API路由包
"""
from .convert import router as convert_router
from .status import router as status_router
from .static import router as static_router
from .health import router as health_router
from .auth import router as auth_router

__all__ = [
    "convert_router",
    "status_router", 
    "static_router",
    "health_router",
    "auth_router"
]