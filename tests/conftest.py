"""
测试配置
"""
import os
import json
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import pytest_asyncio
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

# 先设置环境变量禁用认证
os.environ["AUTH_ENABLED"] = "false"

from app.config import Settings, settings as global_settings
from app.database import Base, get_database_session

# 为测试环境创建特殊的应用实例
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app import __version__, __description__
from app.api import convert_router, status_router, static_router, health_router, auth_router, async_convert_router

# 创建测试应用
test_app = FastAPI(
    title="pdf2othersAPI-Test",
    description=__description__,
    version=__version__,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json"
)

# 添加CORS中间件
test_app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由（不添加认证中间件）
test_app.include_router(health_router)
test_app.include_router(auth_router)
test_app.include_router(convert_router)
test_app.include_router(async_convert_router)
test_app.include_router(status_router)
test_app.include_router(static_router)

# 模拟权限检查中间件
from starlette.middleware.base import BaseHTTPMiddleware
from app.models.api_key import ApiKey
from app.auth.permissions import Permission

def _build_mock_api_key(
    *,
    key_id: str,
    name: str,
    permissions: list[str],
    usage_count: int = 0,
    rate_limit_per_hour: int | None = None,
    expires_in_days: int = 30,
    is_active: bool = True,
) -> ApiKey:
    """构造具有必要字段的模拟API密钥对象"""
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=expires_in_days) if expires_in_days else None
    api_key = ApiKey(
        id=key_id,
        name=name,
        key_hash="mock-hash",
        description="Mock API key",
        is_active=is_active,
        usage_count=usage_count,
        rate_limit_per_hour=rate_limit_per_hour,
        permissions=json.dumps(permissions) if permissions else None,
        created_at=now,
        updated_at=now,
        expires_at=expires_at,
        last_used_at=now
    )
    return api_key


class MockAuthMiddleware(BaseHTTPMiddleware):
    _public_paths = {
        "/",
        "/docs",
        "/redoc",
        "/openapi.json",
        "/health",
        "/auth/permissions"
    }

    def __init__(self, app):
        super().__init__(app)
        self._mock_keys = {
            "valid-test-key": _build_mock_api_key(
                key_id="mock-valid-key",
                name="Valid Test Key",
                permissions=[
                    Permission.CONVERT_PDF.value,
                    Permission.VIEW_STATUS.value
                ],
                usage_count=10
            ),
            "test-admin-key": _build_mock_api_key(
                key_id="mock-admin-key",
                name="Admin Test Key",
                permissions=[
                    Permission.CONVERT_PDF.value,
                    Permission.VIEW_STATUS.value,
                    Permission.ADMIN_KEYS.value
                ],
                usage_count=5
            ),
        }

    def _is_public(self, path: str) -> bool:
        if path in self._public_paths:
            return True
        for public_path in self._public_paths:
            if public_path.endswith("/") and path.startswith(public_path):
                return True
        return False

    async def dispatch(self, request, call_next):
        path = request.url.path

        if self._is_public(path):
            request.state.api_key = None
            return await call_next(request)

        api_key_header = request.headers.get("X-API-Key")

        if not api_key_header:
            request.state.api_key = None
            return await call_next(request)

        mock_key = self._mock_keys.get(api_key_header)
        if not mock_key:
            return JSONResponse(
                status_code=401,
                content={
                    "error": "invalid_api_key",
                    "message": "无效的API密钥",
                    "timestamp": datetime.now(timezone.utc).timestamp()
                }
            )

        # Debug log for testing environment
        request.state.injected_api_key_id = mock_key.id
        request.state.api_key = mock_key
        response = await call_next(request)
        return response

# 添加模拟认证中间件
test_app.add_middleware(MockAuthMiddleware)


@test_app.get("/")
async def root():
    """测试应用根端点"""
    return {
        "name": "pdf2othersAPI-Test",
        "version": __version__,
        "description": __description__,
        "docs": "/docs",
        "health": "/health"
    }


# 测试环境配置
test_settings = Settings(
    db_engine="postgresql",
    db_name="pdf2others_test",
    db_user="test",
    db_password="test",
    db_host="localhost",
    db_port=5432,
    pdfs_path=str(Path(tempfile.gettempdir()) / "test_storage"),
    tmp_trs_dir=str(Path(tempfile.gettempdir()) / "test_tmp"),
    vllm_api_key="test_key",
    vllm_api_url="http://mock-vllm:38800",
    api_base_url="http://testserver",
    secret_key="test_secret_key",
    log_level="DEBUG",
    auth_enabled=False  # 在测试环境中禁用认证
)

# 覆盖全局设置
import app.config
app.config.settings = test_settings


# 创建测试数据库引擎
test_engine = create_async_engine(
    "sqlite+aiosqlite:///./test.db",
    echo=True
)

TestSessionLocal = async_sessionmaker(
    bind=test_engine,
    class_=AsyncSession,
    expire_on_commit=False
)


async def get_test_database_session():
    """获取测试数据库会话"""
    async with TestSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


# 覆盖依赖
test_app.dependency_overrides[get_database_session] = get_test_database_session


@pytest.fixture(scope="session")
def test_client():
    """测试客户端"""
    with TestClient(test_app) as client:
        yield client


@pytest.fixture(scope="function")
def test_db():
    """测试数据库"""
    import asyncio
    
    async def setup_db():
        async with test_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    
    async def teardown_db():
        async with test_engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
    
    # 创建数据库表
    loop = asyncio.get_event_loop()
    loop.run_until_complete(setup_db())
    
    yield
    
    # 清理数据库表
    loop.run_until_complete(teardown_db())


@pytest.fixture
def sample_pdf_content():
    """示例PDF内容（模拟）"""
    return b"%PDF-1.4\n1 0 obj\n<<\n/Type /Catalog\n/Pages 2 0 R\n>>\nendobj\n"


@pytest.fixture
def temp_dir():
    """临时目录"""
    with tempfile.TemporaryDirectory() as tmp_dir:
        yield Path(tmp_dir)


@pytest_asyncio.fixture
async def db_session(test_db):
    """提供测试数据库会话"""
    async with TestSessionLocal() as session:
        try:
            yield session
        finally:
            if session.in_transaction():
                await session.rollback()


@pytest_asyncio.fixture
async def async_test_client(test_db):
    """异步HTTP客户端"""
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client