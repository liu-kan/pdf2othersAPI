"""
测试配置
"""
import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from app.config import Settings
from app.database import Base, get_database_session
from main import app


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
    log_level="DEBUG"
)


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
app.dependency_overrides[get_database_session] = get_test_database_session


@pytest.fixture(scope="session")
def test_client():
    """测试客户端"""
    with TestClient(app) as client:
        yield client


@pytest.fixture(scope="function")
async def test_db():
    """测试数据库"""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    yield
    
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture
def sample_pdf_content():
    """示例PDF内容（模拟）"""
    return b"%PDF-1.4\n1 0 obj\n<<\n/Type /Catalog\n/Pages 2 0 R\n>>\nendobj\n"


@pytest.fixture
def temp_dir():
    """临时目录"""
    with tempfile.TemporaryDirectory() as tmp_dir:
        yield Path(tmp_dir)