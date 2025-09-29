#!/usr/bin/env python3
"""
API密钥生成和管理工具
"""

import asyncio
import sys
from pathlib import Path
from typing import List, Optional

# 添加项目根目录到Python路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.database import AsyncSessionLocal
from app.services.auth_service import AuthService
from app.schemas.auth_schemas import CreateApiKeyRequest
from app.auth.permissions import get_all_permissions


async def create_api_key(
    name: str,
    description: str = None,
    permissions: List[str] = None,
    expires_days: int = None,
    rate_limit: int = None
):
    """创建API密钥"""
    async with AsyncSessionLocal() as session:
        auth_service = AuthService(session)
        
        request = CreateApiKeyRequest(
            name=name,
            description=description,
            permissions=permissions or [],
            expires_days=expires_days,
            rate_limit_per_hour=rate_limit
        )
        
        try:
            api_key, key_record = await auth_service.create_api_key(request)
            await session.commit()
            
            print("✅ API密钥创建成功！")
            print(f"密钥: {api_key}")
            print(f"ID: {key_record.id}")
            print(f"名称: {key_record.name}")
            print(f"权限: {', '.join(key_record.get_permissions_list())}")
            if key_record.rate_limit_per_hour:
                print(f"速率限制: {key_record.rate_limit_per_hour}/小时")
            if key_record.expires_at:
                print(f"过期时间: {key_record.expires_at}")
            
            return api_key, key_record.id
            
        except Exception as e:
            print(f"❌ 创建失败: {e}")
            return None, None


async def list_api_keys():
    """列出所有API密钥"""
    async with AsyncSessionLocal() as session:
        auth_service = AuthService(session)
        
        try:
            keys, total = await auth_service.list_api_keys(limit=1000)
            
            print(f"📋 共找到 {total} 个API密钥:")
            print("-" * 80)
            
            for key in keys:
                status = "🟢 活跃" if key.is_active else "🔴 禁用"
                if key.is_expired:
                    status = "⏰ 过期"
                
                print(f"ID: {key.id}")
                print(f"名称: {key.name}")
                print(f"状态: {status}")
                print(f"权限: {', '.join(key.get_permissions_list())}")
                print(f"使用次数: {key.usage_count}")
                if key.last_used_at:
                    print(f"最后使用: {key.last_used_at}")
                print(f"创建时间: {key.created_at}")
                print("-" * 80)
                
        except Exception as e:
            print(f"❌ 查询失败: {e}")


async def revoke_api_key(key_id: str):
    """撤销API密钥"""
    async with AsyncSessionLocal() as session:
        auth_service = AuthService(session)
        
        try:
            success = await auth_service.revoke_api_key(key_id)
            await session.commit()
            
            if success:
                print("✅ API密钥已撤销")
            else:
                print("❌ API密钥不存在")
                
        except Exception as e:
            print(f"❌ 撤销失败: {e}")


async def delete_api_key(key_id: str):
    """删除API密钥"""
    async with AsyncSessionLocal() as session:
        auth_service = AuthService(session)
        
        try:
            success = await auth_service.delete_api_key(key_id)
            await session.commit()
            
            if success:
                print("✅ API密钥已删除")
            else:
                print("❌ API密钥不存在")
                
        except Exception as e:
            print(f"❌ 删除失败: {e}")


def show_help():
    """显示帮助信息"""
    print("🔑 API密钥管理工具")
    print("=" * 50)
    print("用法:")
    print("  python tools/api_key_manager.py <command> [options]")
    print()
    print("命令:")
    print("  create    - 创建新的API密钥")
    print("  list      - 列出所有API密钥")
    print("  revoke    - 撤销API密钥")
    print("  delete    - 删除API密钥")
    print("  perms     - 显示所有可用权限")
    print("  help      - 显示此帮助信息")
    print()
    print("创建密钥示例:")
    print("  python tools/api_key_manager.py create")
    print("  # 按提示输入相关信息")
    print()
    print("撤销密钥示例:")
    print("  python tools/api_key_manager.py revoke <key-id>")


def show_permissions():
    """显示所有可用权限"""
    permissions = get_all_permissions()
    print("📋 可用权限:")
    print("-" * 30)
    for perm in permissions:
        description = {
            "convert:pdf": "PDF转换权限",
            "status:view": "状态查看权限",
            "files:manage": "文件管理权限",
            "admin:keys": "API密钥管理权限",
            "admin:*": "所有管理员权限"
        }.get(perm, "未知权限")
        print(f"  {perm}: {description}")


async def interactive_create():
    """交互式创建API密钥"""
    print("🔑 创建新的API密钥")
    print("=" * 30)
    
    # 获取基本信息
    name = input("密钥名称: ").strip()
    if not name:
        print("❌ 密钥名称不能为空")
        return
    
    description = input("描述 (可选): ").strip() or None
    
    # 选择权限
    print("\n可用权限:")
    all_perms = get_all_permissions()
    for i, perm in enumerate(all_perms, 1):
        print(f"  {i}. {perm}")
    
    print("\n请选择权限 (输入数字，多个权限用逗号分隔，如: 1,2):")
    perm_input = input("权限选择: ").strip()
    
    selected_perms = []
    if perm_input:
        try:
            indices = [int(x.strip()) for x in perm_input.split(",")]
            selected_perms = [all_perms[i-1] for i in indices if 1 <= i <= len(all_perms)]
        except (ValueError, IndexError):
            print("❌ 权限选择格式错误")
            return
    
    # 其他选项
    expires_input = input("过期天数 (留空表示永不过期): ").strip()
    expires_days = None
    if expires_input:
        try:
            expires_days = int(expires_input)
        except ValueError:
            print("❌ 过期天数必须是整数")
            return
    
    rate_input = input("每小时速率限制 (留空表示无限制): ").strip()
    rate_limit = None
    if rate_input:
        try:
            rate_limit = int(rate_input)
        except ValueError:
            print("❌ 速率限制必须是整数")
            return
    
    # 创建密钥
    await create_api_key(
        name=name,
        description=description,
        permissions=selected_perms,
        expires_days=expires_days,
        rate_limit=rate_limit
    )


async def main():
    """主函数"""
    if len(sys.argv) < 2:
        show_help()
        return
    
    command = sys.argv[1].lower()
    
    if command == "help":
        show_help()
    elif command == "perms":
        show_permissions()
    elif command == "list":
        await list_api_keys()
    elif command == "create":
        await interactive_create()
    elif command == "revoke":
        if len(sys.argv) < 3:
            print("❌ 请提供要撤销的密钥ID")
            return
        await revoke_api_key(sys.argv[2])
    elif command == "delete":
        if len(sys.argv) < 3:
            print("❌ 请提供要删除的密钥ID")
            return
        # 确认删除
        confirm = input(f"确定要删除密钥 {sys.argv[2]} 吗? (y/N): ")
        if confirm.lower() == 'y':
            await delete_api_key(sys.argv[2])
        else:
            print("取消删除")
    else:
        print(f"❌ 未知命令: {command}")
        show_help()


if __name__ == "__main__":
    asyncio.run(main())