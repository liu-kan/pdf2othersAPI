#!/usr/bin/env python3
"""
数据库初始化脚本
用于初始化PDF2OTHERS API的完整数据库结构和默认数据
"""

import asyncio
import os
import sys
from pathlib import Path

# 添加项目根目录到Python路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.database import engine, Base
from app.models import FileRecord, ProcessingJob, ApiKey, ApiKeyUsageLog
from app.services.auth_service import AuthService
from app.schemas.auth_schemas import CreateApiKeyRequest


async def init_database_schema():
    """初始化数据库表结构"""
    print("🔧 正在创建数据库表结构...")
    
    async with engine.begin() as conn:
        # 删除所有表（慎用！）
        if os.getenv("DROP_EXISTING_TABLES", "false").lower() == "true":
            print("⚠️  删除现有表...")
            await conn.run_sync(Base.metadata.drop_all)
        
        # 创建所有表
        await conn.run_sync(Base.metadata.create_all)
    
    print("✅ 数据库表结构创建完成")


async def create_default_api_keys():
    """创建默认API密钥（使用固定的演示密钥）"""
    print("🔑 正在创建默认API密钥...")
    
    from app.database import AsyncSessionLocal
    
    async with AsyncSessionLocal() as session:
        auth_service = AuthService(session)
        
        # 默认管理员密钥（固定明文）
        admin_request = CreateApiKeyRequest(
            name="admin-default",
            description="默认管理员API密钥 - 生产环境必须更改",
            permissions=["admin:*"],
            expires_days=365  # 1年后过期
        )
        
        try:
            admin_key = "pdf2others-admin-2024-demo"
            _, admin_record = await auth_service.create_fixed_api_key(admin_key, admin_request)
            print(f"✅ 管理员密钥创建成功: {admin_key}")
            print(f"   密钥ID: {admin_record.id}")
            print(f"   权限: {admin_record.get_permissions_list()}")
        except Exception as e:
            print(f"❌ 管理员密钥创建失败: {e}")
        
        # 默认转换密钥（固定明文）
        converter_request = CreateApiKeyRequest(
            name="converter-default",
            description="默认转换API密钥 - 生产环境必须更改",
            permissions=["convert:pdf", "status:view"],
            rate_limit_per_hour=100,
            expires_days=365
        )
        
        try:
            converter_key = "pdf2others-convert-2024-demo"
            _, converter_record = await auth_service.create_fixed_api_key(converter_key, converter_request)
            print(f"✅ 转换密钥创建成功: {converter_key}")
            print(f"   密钥ID: {converter_record.id}")
            print(f"   权限: {converter_record.get_permissions_list()}")
            print(f"   速率限制: {converter_record.rate_limit_per_hour}/小时")
        except Exception as e:
            print(f"❌ 转换密钥创建失败: {e}")
        
        # 只读密钥（固定明文）
        readonly_request = CreateApiKeyRequest(
            name="readonly-default",
            description="默认只读API密钥 - 仅用于状态查询",
            permissions=["status:view"],
            rate_limit_per_hour=200,
            expires_days=365
        )
        
        try:
            readonly_key = "pdf2others-readonly-2024-demo"
            _, readonly_record = await auth_service.create_fixed_api_key(readonly_key, readonly_request)
            print(f"✅ 只读密钥创建成功: {readonly_key}")
            print(f"   密钥ID: {readonly_record.id}")
            print(f"   权限: {readonly_record.get_permissions_list()}")
            print(f"   速率限制: {readonly_record.rate_limit_per_hour}/小时")
        except Exception as e:
            print(f"❌ 只读密钥创建失败: {e}")
        
        await session.commit()


async def verify_database_setup():
    """验证数据库设置"""
    print("🔍 正在验证数据库设置...")
    
    from app.database import AsyncSessionLocal
    from sqlalchemy import select, func
    
    async with AsyncSessionLocal() as session:
        # 检查表是否存在
        tables_to_check = [
            (FileRecord, "文件记录表"),
            (ProcessingJob, "处理任务表"),
            (ApiKey, "API密钥表"),
            (ApiKeyUsageLog, "API使用日志表")
        ]
        
        for model, description in tables_to_check:
            try:
                stmt = select(func.count()).select_from(model)
                result = await session.execute(stmt)
                count = result.scalar()
                print(f"✅ {description}: {count} 条记录")
            except Exception as e:
                print(f"❌ {description}验证失败: {e}")
        
        # 检查API密钥
        try:
            stmt = select(ApiKey).where(ApiKey.is_active == True)
            result = await session.execute(stmt)
            active_keys = result.scalars().all()
            print(f"✅ 活跃API密钥: {len(active_keys)} 个")
            
            for key in active_keys:
                print(f"   - {key.name}: {', '.join(key.get_permissions_list())}")
        except Exception as e:
            print(f"❌ API密钥检查失败: {e}")


async def show_usage_instructions():
    """显示使用说明"""
    print("\n" + "="*60)
    print("🎉 数据库初始化完成！")
    print("="*60)
    print("\n📋 后续步骤:")
    print("1. 更新.env文件中的数据库配置")
    print("2. 启动应用: python main.py")
    print("3. 访问API文档: http://localhost:8000/docs")
    print("4. 使用下列API密钥进行测试")
    print("\n🔑 可用的API密钥:")
    print("- 管理员密钥: pdf2others-admin-2024-demo")
    print("- 转换密钥: pdf2others-convert-2024-demo")
    print("- 只读密钥: pdf2others-readonly-2024-demo")
    print("\n⚠️  安全提醒:")
    print("- 生产环境中请立即更改默认API密钥")
    print("- 定期轮换API密钥")
    print("- 监控API使用情况")
    print("- 设置适当的速率限制")
    print("\n📚 API密钥使用方法:")
    print("在请求头中添加: X-API-Key: <your-api-key>")
    print("或在Authorization头中添加: Bearer <your-api-key>")
    print("\n📦 快速测试命令:")
    print('curl -X POST "http://localhost:8000/api/v1/convert" \\\\')
    print('  -H "X-API-Key: pdf2others-convert-2024-demo" \\\\')
    print('  -F "file=@your-document.pdf" \\\\')
    print('  -F "output_format=both"')
    print("="*60)


async def main():
    """主函数"""
    print("🚀 开始初始化PDF2OTHERS API数据库...")
    print("="*60)
    
    try:
        # 初始化数据库表结构
        await init_database_schema()
        
        # 创建默认API密钥
        await create_default_api_keys()
        
        # 验证数据库设置
        await verify_database_setup()
        
        # 显示使用说明
        await show_usage_instructions()
        
    except Exception as e:
        print(f"❌ 初始化失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    finally:
        # 关闭数据库连接
        await engine.dispose()


if __name__ == "__main__":
    # 运行初始化
    asyncio.run(main())