#!/usr/bin/env python3
"""
完整的认证流程测试
"""
import asyncio
from app.database import AsyncSessionLocal
from app.services.auth_service import AuthService
from app.middleware.auth_middleware import APIKeyAuthMiddleware

async def test_complete_flow():
    """测试完整的认证流程"""
    api_key = "pdf2others-convert-2024-demo"
    
    print(f"测试API密钥: {api_key}")
    
    # 步骤1: 直接测试AuthService
    print("\n=== 步骤1: 测试AuthService ===")
    async with AsyncSessionLocal() as session:
        auth_service = AuthService(session)
        key_record = await auth_service.validate_api_key(api_key)
        if key_record:
            print(f"✅ AuthService验证成功")
            print(f"   密钥名称: {key_record.name}")
            print(f"   权限: {key_record.get_permissions_list()}")
            print(f"   过期状态: {key_record.is_expired}")
        else:
            print("❌ AuthService验证失败")
            return
    
    # 步骤2: 模拟中间件认证流程
    print("\n=== 步骤2: 模拟中间件认证 ===")
    
    from fastapi import Request
    from fastapi.responses import JSONResponse
    from starlette.datastructures import Headers
    
    # 创建模拟请求
    class MockRequest:
        def __init__(self, headers):
            self.headers = headers
            self.url = type('MockURL', (), {'path': '/auth/me'})()
            self.state = type('MockState', (), {})()
            self.method = "GET"
            self.query_params = {}
            self.client = type('MockClient', (), {'host': '127.0.0.1'})()
    
    mock_headers = {"X-API-Key": api_key}
    mock_request = MockRequest(mock_headers)
    
    # 创建中间件实例
    middleware = APIKeyAuthMiddleware(None)
    
    # 测试API密钥提取
    extracted_key = middleware._extract_api_key(mock_request)
    print(f"提取的API密钥: {extracted_key}")
    
    if extracted_key == api_key:
        print("✅ API密钥提取成功")
    else:
        print("❌ API密钥提取失败")
    
    # 步骤3: 测试完整验证
    print("\n=== 步骤3: 完整验证测试 ===")
    try:
        async with AsyncSessionLocal() as db_session:
            auth_service = AuthService(db_session)
            key_record = await auth_service.validate_api_key(extracted_key)
            
            if key_record:
                print(f"✅ 完整验证成功")
                print(f"   这是我们期望在中间件中得到的结果")
            else:
                print("❌ 完整验证失败")
    except Exception as e:
        print(f"❌ 验证过程出错: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_complete_flow())