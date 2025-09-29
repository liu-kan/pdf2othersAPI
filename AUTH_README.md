# PDF2OTHERS API 认证系统

本文档说明如何使用PDF2OTHERS API的新认证系统。

## 概述

PDF2OTHERS API现在使用基于API密钥的认证系统，替代了之前对VLLM_API_KEY的依赖。认证系统提供：

- 基于数据库的API密钥管理
- 细粒度权限控制
- 使用日志记录和统计
- 速率限制
- 密钥过期管理

## 快速开始

### 1. 环境设置

1. 复制环境配置文件：
```bash
cp .env.example .env
```

2. 编辑`.env`文件，设置必要的配置：
```bash
# 数据库配置
DB_PASSWORD=your_db_password
DB_USER=postgres
DB_HOST=localhost
DB_PORT=5432
DB_NAME=pdf2others

# 安全配置
SECRET_KEY=your_super_secret_key_here
API_KEY_HEADER=X-API-Key

# 其他配置...
```

### 2. 安装依赖

```bash
# 创建虚拟环境
python3 -m venv venv
source venv/bin/activate

# 安装依赖
pip install -r requirements.txt
```

### 3. 初始化数据库

使用Python脚本初始化：
```bash
python3 init_database.py
```

或使用SQL脚本：
```bash
psql -d pdf2others -f scripts/init_database.sql
```

### 4. 启动应用

```bash
python3 main.py
```

## 权限系统

### 可用权限

| 权限 | 描述 |
|------|------|
| `convert:pdf` | PDF转换权限 |
| `status:view` | 状态查看权限 |
| `files:manage` | 文件管理权限 |
| `admin:keys` | API密钥管理权限 |
| `admin:*` | 所有管理员权限 |

### 权限控制

每个API端点都有相应的权限要求：

- `/api/v1/convert` - 需要 `convert:pdf` 权限
- `/api/v1/status/*` - 需要 `status:view` 权限
- `/auth/keys/*` - 需要 `admin:keys` 权限
- `/auth/me` - 任何有效API密钥都可访问

## API密钥管理

### 使用管理工具

提供了一个命令行工具来管理API密钥：

```bash
# 查看帮助
python3 tools/api_key_manager.py help

# 创建新密钥
python3 tools/api_key_manager.py create

# 列出所有密钥
python3 tools/api_key_manager.py list

# 撤销密钥
python3 tools/api_key_manager.py revoke <key-id>

# 删除密钥
python3 tools/api_key_manager.py delete <key-id>

# 查看所有权限
python3 tools/api_key_manager.py perms
```

### 使用API管理

#### 创建API密钥

```bash
curl -X POST "http://localhost:8000/auth/keys" \
  -H "X-API-Key: your-admin-key" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "my-api-key",
    "description": "我的API密钥",
    "permissions": ["convert:pdf", "status:view"],
    "expires_days": 30,
    "rate_limit_per_hour": 100
  }'
```

#### 列出API密钥

```bash
curl "http://localhost:8000/auth/keys" \
  -H "X-API-Key: your-admin-key"
```

#### 获取当前密钥信息

```bash
curl "http://localhost:8000/auth/me" \
  -H "X-API-Key: your-api-key"
```

## 客户端使用

### 认证方式

支持三种认证方式：

1. **X-API-Key 请求头**（推荐）：
```bash
curl "http://localhost:8000/api/v1/status/task-id" \
  -H "X-API-Key: your-api-key"
```

2. **Authorization Bearer 头**：
```bash
curl "http://localhost:8000/api/v1/status/task-id" \
  -H "Authorization: Bearer your-api-key"
```

3. **查询参数**：
```bash
curl "http://localhost:8000/api/v1/status/task-id?api_key=your-api-key"
```

### 转换PDF文件

```bash
curl -X POST "http://localhost:8000/api/v1/convert" \
  -H "X-API-Key: your-converter-key" \
  -F "file=@document.pdf" \
  -F "output_format=both"
```

### Python客户端示例

```python
import httpx

class PDF2OthersClient:
    def __init__(self, base_url: str, api_key: str):
        self.base_url = base_url
        self.headers = {"X-API-Key": api_key}
    
    async def convert_pdf(self, file_path: str, output_format: str = "both"):
        async with httpx.AsyncClient() as client:
            with open(file_path, "rb") as f:
                files = {"file": f}
                data = {"output_format": output_format}
                
                response = await client.post(
                    f"{self.base_url}/api/v1/convert",
                    files=files,
                    data=data,
                    headers=self.headers
                )
                
                return response.json()
    
    async def get_status(self, task_id: str):
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.base_url}/api/v1/status/{task_id}",
                headers=self.headers
            )
            return response.json()

# 使用示例
client = PDF2OthersClient("http://localhost:8000", "your-api-key")
result = await client.convert_pdf("document.pdf")
```

## 配置选项

### 认证配置

```bash
# 启用/禁用认证
AUTH_ENABLED=true

# API密钥请求头名称
API_KEY_HEADER=X-API-Key

# 默认API密钥长度
API_KEY_LENGTH=32

# 每个用户最大API密钥数量
MAX_API_KEYS_PER_USER=10
```

### 公开端点

以下端点无需认证：
- `/` - 根端点
- `/docs` - API文档
- `/redoc` - API文档（备选）
- `/openapi.json` - OpenAPI规范
- `/health` - 健康检查
- `/auth/permissions` - 权限列表

## 安全最佳实践

### 1. 密钥管理

- 定期轮换API密钥
- 为不同用途创建不同的密钥
- 设置适当的过期时间
- 使用最小权限原则

### 2. 生产环境

- 更改所有默认API密钥
- 使用强密钥（至少32字符）
- 启用HTTPS
- 配置防火墙规则
- 监控API使用情况

### 3. 速率限制

```bash
# 在创建密钥时设置速率限制
{
  "rate_limit_per_hour": 100  // 每小时最多100次请求
}
```

## 故障排除

### 常见错误

1. **401 Unauthorized**
   - 检查API密钥是否正确
   - 确认密钥未过期
   - 检查密钥是否处于活跃状态

2. **403 Forbidden**
   - 检查权限配置
   - 确认端点所需权限

3. **429 Too Many Requests**
   - 检查速率限制设置
   - 减少请求频率

### 调试

启用调试日志：
```bash
LOG_LEVEL=DEBUG
```

检查API密钥状态：
```bash
curl "http://localhost:8000/auth/me" \
  -H "X-API-Key: your-api-key"
```

## 迁移指南

### 从旧版本迁移

1. 更新配置文件，移除`VLLM_API_KEY`依赖
2. 运行数据库初始化脚本
3. 创建新的API密钥
4. 更新客户端代码以使用新的认证方式

### 向后兼容性

- VLLM配置保留但不用于认证
- 现有的文件和处理任务数据保持不变
- API端点路径未改变，仅添加了认证要求

## 支持

如有问题，请检查：
1. 日志文件
2. API文档：`http://localhost:8000/docs`
3. 数据库连接状态
4. 环境配置

---

**注意**：请确保在生产环境中更改所有默认密钥和配置！