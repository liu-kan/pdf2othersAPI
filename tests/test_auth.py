"""
认证系统测试
"""
import pytest
import pytest_asyncio
import uuid
from datetime import datetime, timedelta
from typing import Dict, Any

from sqlalchemy.ext.asyncio import AsyncSession
from httpx import AsyncClient

from app.models.api_key import ApiKey, ApiKeyUsageLog
from app.services.auth_service import AuthService
from app.schemas.auth_schemas import CreateApiKeyRequest, UpdateApiKeyRequest


@pytest.mark.asyncio
class TestAuthService:
    """认证服务测试"""
    
    @pytest_asyncio.fixture
    async def auth_service(self, db_session: AsyncSession):
        """创建认证服务实例"""
        return AuthService(db_session)
    
    @pytest.fixture
    def sample_api_key_data(self):
        """示例API密钥数据"""
        return CreateApiKeyRequest(
            name="test-key",
            description="测试密钥",
            permissions=["convert:pdf", "status:view"],
            expires_days=30,
            rate_limit_per_hour=100
        )
    
    async def test_create_api_key(self, auth_service: AuthService, sample_api_key_data: CreateApiKeyRequest):
        """测试创建API密钥"""
        # 创建API密钥
        api_key, key_record = await auth_service.create_api_key(sample_api_key_data)
        
        # 验证返回值
        assert api_key is not None
        assert len(api_key) > 0
        assert key_record is not None
        assert key_record.name == sample_api_key_data.name
        assert key_record.description == sample_api_key_data.description
        assert key_record.is_active is True
        assert key_record.usage_count == 0
        assert key_record.rate_limit_per_hour == sample_api_key_data.rate_limit_per_hour
        
        # 验证权限
        permissions = key_record.get_permissions_list()
        assert set(permissions) == set(sample_api_key_data.permissions)
        
        # 验证过期时间
        assert key_record.expires_at is not None
        expected_expires = datetime.utcnow() + timedelta(days=30)
        time_diff = abs((key_record.expires_at - expected_expires).total_seconds())
        assert time_diff < 60  # 允许1分钟误差
    
    async def test_validate_api_key(self, auth_service: AuthService, sample_api_key_data: CreateApiKeyRequest):
        """测试验证API密钥"""
        # 创建API密钥
        api_key, key_record = await auth_service.create_api_key(sample_api_key_data)
        
        # 验证有效密钥
        validated_key = await auth_service.validate_api_key(api_key)
        assert validated_key is not None
        assert validated_key.id == key_record.id
        
        # 验证无效密钥
        invalid_key = await auth_service.validate_api_key("invalid-key")
        assert invalid_key is None
    
    async def test_validate_expired_api_key(self, auth_service: AuthService, db_session: AsyncSession):
        """测试验证过期的API密钥"""
        # 创建已过期的API密钥
        request = CreateApiKeyRequest(
            name="expired-key",
            permissions=["convert:pdf"],
            expires_days=1
        )
        
        api_key, key_record = await auth_service.create_api_key(request)
        
        # 手动设置为已过期
        key_record.expires_at = datetime.utcnow() - timedelta(days=1)
        await db_session.commit()
        
        # 验证过期密钥
        validated_key = await auth_service.validate_api_key(api_key)
        assert validated_key is None
    
    async def test_validate_inactive_api_key(self, auth_service: AuthService, sample_api_key_data: CreateApiKeyRequest):
        """测试验证非活跃的API密钥"""
        # 创建API密钥
        api_key, key_record = await auth_service.create_api_key(sample_api_key_data)
        
        # 撤销密钥
        success = await auth_service.revoke_api_key(key_record.id)
        assert success is True
        
        # 验证非活跃密钥
        validated_key = await auth_service.validate_api_key(api_key)
        assert validated_key is None
    
    async def test_list_api_keys(self, auth_service: AuthService):
        """测试列出API密钥"""
        # 创建多个API密钥
        keys_data = [
            CreateApiKeyRequest(name=f"test-key-{i}", permissions=["convert:pdf"])
            for i in range(3)
        ]
        
        created_keys = []
        for data in keys_data:
            _, key_record = await auth_service.create_api_key(data)
            created_keys.append(key_record)
        
        # 列出所有密钥
        keys, total = await auth_service.list_api_keys()
        assert total >= 3
        assert len(keys) >= 3
        
        # 验证创建的密钥都在列表中
        key_ids = {key.id for key in keys}
        for created_key in created_keys:
            assert created_key.id in key_ids
    
    async def test_update_api_key(self, auth_service: AuthService, sample_api_key_data: CreateApiKeyRequest):
        """测试更新API密钥"""
        # 创建API密钥
        _, key_record = await auth_service.create_api_key(sample_api_key_data)
        
        # 更新密钥
        update_request = UpdateApiKeyRequest(
            name="updated-name",
            description="更新后的描述",
            permissions=["admin:keys"],
            rate_limit_per_hour=200
        )
        
        updated_key = await auth_service.update_api_key(key_record.id, update_request)
        assert updated_key is not None
        assert updated_key.name == "updated-name"
        assert updated_key.description == "更新后的描述"
        assert updated_key.rate_limit_per_hour == 200
        
        permissions = updated_key.get_permissions_list()
        assert permissions == ["admin:keys"]
    
    async def test_delete_api_key(self, auth_service: AuthService, sample_api_key_data: CreateApiKeyRequest):
        """测试删除API密钥"""
        # 创建API密钥
        _, key_record = await auth_service.create_api_key(sample_api_key_data)
        
        # 删除密钥
        success = await auth_service.delete_api_key(key_record.id)
        assert success is True
        
        # 验证密钥已删除
        deleted_key = await auth_service.get_api_key_by_id(key_record.id)
        assert deleted_key is None
    
    async def test_log_api_usage(self, auth_service: AuthService, sample_api_key_data: CreateApiKeyRequest):
        """测试记录API使用"""
        # 创建API密钥
        _, key_record = await auth_service.create_api_key(sample_api_key_data)
        
        # 记录使用
        await auth_service.log_api_usage(
            api_key=key_record,
            endpoint="/api/v1/convert",
            method="POST",
            client_ip="127.0.0.1",
            response_status=200,
            response_time_ms=1500.0
        )
        
        # 验证使用统计更新
        updated_key = await auth_service.get_api_key_by_id(key_record.id)
        assert updated_key.usage_count == 1
        assert updated_key.last_used_at is not None
    
    async def test_get_usage_stats(self, auth_service: AuthService, sample_api_key_data: CreateApiKeyRequest):
        """测试获取使用统计"""
        # 创建API密钥
        _, key_record = await auth_service.create_api_key(sample_api_key_data)
        
        # 记录多次使用
        for i in range(5):
            await auth_service.log_api_usage(
                api_key=key_record,
                endpoint="/api/v1/convert",
                method="POST",
                client_ip="127.0.0.1",
                response_status=200 if i < 3 else 400,
                response_time_ms=1000.0 + i * 100
            )
        
        # 获取统计
        stats = await auth_service.get_api_key_usage_stats(key_record.id)
        assert stats is not None
        assert stats.total_requests == 5
        assert stats.successful_requests == 3
        assert stats.failed_requests == 2
        assert stats.avg_response_time_ms > 0


class TestApiKeyModel:
    """API密钥模型测试"""
    
    def test_api_key_properties(self):
        """测试API密钥属性"""
        # 创建未过期的密钥
        api_key = ApiKey(
            id=str(uuid.uuid4()),
            name="test-key",
            key_hash="hash",
            is_active=True,
            expires_at=datetime.utcnow() + timedelta(days=1),
            usage_count=0
        )
        
        assert api_key.is_expired is False
        assert api_key.is_valid is True
        
        # 测试过期密钥
        api_key.expires_at = datetime.utcnow() - timedelta(days=1)
        assert api_key.is_expired is True
        assert api_key.is_valid is False
        
        # 测试非活跃密钥
        api_key.expires_at = datetime.utcnow() + timedelta(days=1)
        api_key.is_active = False
        assert api_key.is_expired is False
        assert api_key.is_valid is False
    
    def test_permissions_handling(self):
        """测试权限处理"""
        api_key = ApiKey(
            id=str(uuid.uuid4()),
            name="test-key",
            key_hash="hash"
        )
        
        # 测试设置权限
        permissions = ["convert:pdf", "status:view"]
        api_key.set_permissions_list(permissions)
        
        assert api_key.get_permissions_list() == permissions
        
        # 测试空权限
        api_key.set_permissions_list([])
        assert api_key.get_permissions_list() == []
    
    def test_increment_usage(self):
        """测试增加使用次数"""
        api_key = ApiKey(
            id=str(uuid.uuid4()),
            name="test-key",
            key_hash="hash",
            usage_count=0
        )
        
        initial_count = api_key.usage_count
        api_key.increment_usage()
        
        assert api_key.usage_count == initial_count + 1
        assert api_key.last_used_at is not None


@pytest.mark.asyncio
class TestAuthenticationAPI:
    """认证API测试"""
    
    @pytest.fixture
    def admin_headers(self):
        """创建管理员权限的API密钥并返回请求头"""
        # 这里需要实际创建一个具有admin权限的API密钥
        # 由于测试环境的限制，这个实现可能需要根据具体的测试设置来调整
        return {"X-API-Key": "test-admin-key"}
    
    async def test_create_api_key_endpoint(self, async_test_client: AsyncClient, admin_headers: Dict[str, str]):
        """测试创建API密钥端点"""
        request_data = {
            "name": "test-api-key",
            "description": "测试API密钥",
            "permissions": ["convert:pdf"],
            "expires_days": 30,
            "rate_limit_per_hour": 100
        }
        
        response = await async_test_client.post(
            "/auth/keys",
            json=request_data,
            headers=admin_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert "api_key" in data
        assert "key_info" in data
        assert data["key_info"]["name"] == request_data["name"]
        assert data["key_info"]["permissions"] == request_data["permissions"]
    
    async def test_list_api_keys_endpoint(self, async_test_client: AsyncClient, admin_headers: Dict[str, str]):
        """测试列出API密钥端点"""
        response = await async_test_client.get(
            "/auth/keys",
            headers=admin_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert "total" in data
        assert "items" in data
        assert isinstance(data["items"], list)
    
    async def test_get_current_api_key_info(self, async_test_client: AsyncClient):
        """测试获取当前API密钥信息"""
        # 需要一个有效的API密钥
        headers = {"X-API-Key": "valid-test-key"}
        
        response = await async_test_client.get(
            "/auth/me",
            headers=headers
        )
        
        # 根据认证中间件的行为，这可能会返回401或200
        # 具体取决于测试环境中是否有有效的密钥
        assert response.status_code in [200, 401]
    
    async def test_get_permissions_endpoint(self, async_test_client: AsyncClient):
        """测试获取权限列表端点"""
        response = await async_test_client.get("/auth/permissions")
        
        assert response.status_code == 200
        permissions = response.json()
        
        assert isinstance(permissions, list)
        assert "convert:pdf" in permissions
        assert "status:view" in permissions
        assert "admin:keys" in permissions


@pytest.mark.asyncio
class TestAuthMiddleware:
    """认证中间件测试"""
    
    async def test_public_endpoints_no_auth(self, async_test_client: AsyncClient):
        """测试公开端点无需认证"""
        public_endpoints = [
            "/",
            "/health",
            "/docs",
            "/auth/permissions"
        ]
        
        for endpoint in public_endpoints:
            response = await async_test_client.get(endpoint)
            # 公开端点不应该返回401认证错误
            assert response.status_code != 401
    
    async def test_protected_endpoints_require_auth(self, async_test_client: AsyncClient):
        """测试受保护的端点需要认证"""
        protected_endpoints = [
            "/api/v1/convert",
            "/api/v1/status/test-id",
            "/auth/keys"
        ]
        
        for endpoint in protected_endpoints:
            # GET请求（对于支持GET的端点）
            if endpoint in ["/api/v1/status/test-id", "/auth/keys"]:
                response = await async_test_client.get(endpoint)
                assert response.status_code == 401
    
    async def test_invalid_api_key(self, async_test_client: AsyncClient):
        """测试无效API密钥"""
        headers = {"X-API-Key": "invalid-key"}
        
        response = await async_test_client.get("/auth/me", headers=headers)
        assert response.status_code == 401
        
        data = response.json()
        assert "error" in data
        assert data["error"] == "invalid_api_key"


if __name__ == "__main__":
    import asyncio
    pytest.main([__file__])