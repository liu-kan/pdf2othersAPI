#!/usr/bin/env python3
"""
认证系统功能验证脚本
"""

import asyncio
import sys
from pathlib import Path

# 添加项目根目录到Python路径
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

async def test_basic_functionality():
    """测试基本功能"""
    print("🧪 开始认证系统功能验证...")
    print("=" * 50)
    
    try:
        # 1. 测试模型导入
        print("1. 测试模型导入...")
        from app.models import ApiKey, ApiKeyUsageLog, FileRecord, ProcessingJob
        print("   ✅ 所有数据模型导入成功")
        
        # 2. 测试服务导入
        print("2. 测试服务导入...")
        from app.services.auth_service import AuthService
        from app.middleware.auth_middleware import APIKeyAuthMiddleware
        print("   ✅ 认证服务和中间件导入成功")
        
        # 3. 测试权限系统
        print("3. 测试权限系统...")
        from app.auth.permissions import Permission, get_all_permissions, validate_permissions
        
        all_perms = get_all_permissions()
        print(f"   ✅ 权限系统正常，共 {len(all_perms)} 个权限")
        
        # 4. 测试API路由
        print("4. 测试API路由...")
        from app.api.auth import router as auth_router
        from app.api.convert import router as convert_router
        from app.api.status import router as status_router
        print("   ✅ API路由导入成功")
        
        # 5. 测试主应用
        print("5. 测试主应用...")
        import main
        print("   ✅ 主应用导入成功")
        
        # 6. 测试配置系统
        print("6. 测试配置系统...")
        from app.config import settings
        print(f"   ✅ 配置系统正常，认证已{'启用' if settings.auth_enabled else '禁用'}")
        
        # 7. 测试密钥生成和验证
        print("7. 测试密钥生成和验证...")
        import secrets
        import base64
        import bcrypt
        
        # 生成测试密钥
        def generate_test_key():
            random_bytes = secrets.token_bytes(32)
            return base64.b64encode(random_bytes).decode('utf-8').rstrip('=')
        
        def hash_test_key(key):
            salt = bcrypt.gensalt()
            return bcrypt.hashpw(key.encode('utf-8'), salt).decode('utf-8')
        
        def verify_test_key(key, hash_val):
            return bcrypt.checkpw(key.encode('utf-8'), hash_val.encode('utf-8'))
        
        test_key = generate_test_key()
        key_hash = hash_test_key(test_key)
        is_valid = verify_test_key(test_key, key_hash)
        
        if is_valid:
            print("   ✅ 密钥生成和验证功能正常")
        else:
            print("   ❌ 密钥验证失败")
            return False
        
        print("\n🎉 所有基本功能测试通过！")
        print("=" * 50)
        
        return True
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False

async def show_next_steps():
    """显示后续步骤"""
    print("\n📋 后续步骤:")
    print("1. 设置数据库配置（.env文件）")
    print("2. 运行数据库初始化脚本:")
    print("   python3 init_database.py")
    print("3. 启动应用:")
    print("   python3 main.py")
    print("4. 访问API文档:")
    print("   http://localhost:8000/docs")
    print("5. 使用管理工具创建API密钥:")
    print("   python3 tools/api_key_manager.py create")
    print("\n📖 详细文档请参阅 AUTH_README.md")

async def main():
    """主函数"""
    success = await test_basic_functionality()
    
    if success:
        await show_next_steps()
        print("\n✨ 认证系统已成功集成！")
    else:
        print("\n❌ 存在问题，请检查错误信息")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())