# PDF2others API 客户端安装和部署指南

## 快速开始

### 1. 克隆或下载项目

```bash
# 如果有git仓库
git clone <repository-url>
cd pdf2othersApiClinet

# 或者直接使用已有的项目目录
cd pdf2othersApiClinet
```

### 2. 安装依赖

```bash
# 安装Python依赖
pip install -r requirements.txt

# 或使用虚拟环境（推荐）
python3 -m venv venv
source venv/bin/activate  # Linux/macOS
# venv\Scripts\activate   # Windows
pip install -r requirements.txt
```

### 3. 验证安装

```bash
# 测试可执行脚本
./pdf2others-client --help

# 或使用Python模块方式运行
python3 -m src.main --help
```

### 4. 基础使用示例

```bash
# 替换为您的实际API密钥和路径
./pdf2others-client \
    --api-key "your_api_key_here" \
    --api-url "http://localhost:8000" \
    -d "/path/to/pdf/files" \
    -o "/path/to/output" \
    -t "md,txt" \
    --structured
```

## 安装方式

### 方式一：直接运行（推荐开发测试）

```bash
cd pdf2othersApiClinet
pip install -r requirements.txt
./pdf2others-client --help
```

### 方式二：作为Python包安装

```bash
cd pdf2othersApiClinet
pip install -e .
pdf2others-client --help
```

### 方式三：生产环境安装

```bash
cd pdf2othersApiClinet
python setup.py sdist bdist_wheel
pip install dist/pdf2others_client-1.0.0-py3-none-any.whl
```

## 环境要求

- **Python**: 3.8+
- **操作系统**: Linux, macOS, Windows
- **网络**: 可访问PDF2others API服务器
- **磁盘空间**: 根据PDF文件大小确定

## 配置说明

### 环境变量支持

客户端支持以下环境变量：

```bash
export PDF2OTHERS_API_URL="http://localhost:8000"
export PDF2OTHERS_API_KEY="your_api_key"
export PDF2OTHERS_OUTPUT_PATH="/default/output/path"
export PDF2OTHERS_CONCURRENCY="5"
export PDF2OTHERS_TIMEOUT="600"
```

### 命令行优先级

配置优先级（高到低）：
1. 命令行参数
2. 环境变量
3. 默认值

## 故障排除

### 常见问题

#### 1. 权限错误
```bash
# 确保脚本有执行权限
chmod +x pdf2others-client

# 确保输出目录有写入权限
chmod 755 /path/to/output
```

#### 2. 依赖缺失
```bash
# 重新安装依赖
pip install --force-reinstall -r requirements.txt

# 检查Python版本
python3 --version
```

#### 3. API连接问题
```bash
# 测试API连接
./pdf2others-client test-connection \
    --api-key "your_key" \
    --api-url "http://localhost:8000"

# 检查网络连接
curl -H "X-API-Key: your_key" http://localhost:8000/api/health
```

#### 4. 导入错误
```bash
# 检查Python路径
export PYTHONPATH="${PYTHONPATH}:$(pwd)/src"
python3 -c "import sys; print(sys.path)"
```

### 调试模式

```bash
# 启用详细日志
./pdf2others-client --verbose [其他参数...]

# 试运行模式
./pdf2others-client --dry-run [其他参数...]

# 检查状态
./pdf2others-client show-status
```

## 性能优化

### 并发设置

```bash
# 根据系统性能调整并发数
./pdf2others-client --concurrency 5 [其他参数...]

# 监控系统资源使用
top  # 或使用 htop
```

### 网络优化

```bash
# 调整超时时间
./pdf2others-client --timeout 600 [其他参数...]

# 使用本地API服务器以提高速度
./pdf2others-client --api-url "http://localhost:8000" [其他参数...]
```

## 卸载

### 删除安装的包

```bash
pip uninstall pdf2others-client
```

### 清理项目文件

```bash
# 删除项目目录
rm -rf pdf2othersApiClinet

# 清理日志和状态文件
rm -f pdf2others.log .pdf2others_state.json
rm -rf .pdf2others_backups
```

## 开发环境设置

### 开发依赖

```bash
pip install -e .[dev]
```

### 代码质量检查

```bash
# 代码格式化
black src/ tests/

# 代码检查
flake8 src/ tests/

# 类型检查
mypy src/
```

### 运行测试

```bash
# 运行所有测试
pytest tests/

# 运行特定测试
pytest tests/test_scanner.py

# 显示覆盖率
pytest --cov=src tests/
```

## 容器化部署

### Dockerfile示例

```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
COPY pdf2others-client .

RUN chmod +x pdf2others-client

ENTRYPOINT ["./pdf2others-client"]
```

### Docker使用

```bash
# 构建镜像
docker build -t pdf2others-client .

# 运行容器
docker run -v /host/pdf/files:/input -v /host/output:/output \
    pdf2others-client \
    --api-key "your_key" \
    --api-url "http://host.docker.internal:8000" \
    -d /input -o /output -t "all"
```

## 支持和贡献

### 获取帮助

- 查看 [README.md](README.md) 了解基本使用
- 查看 [开发指南.md](开发指南.md) 了解技术细节
- 查看 [项目实施规划.md](项目实施规划.md) 了解架构设计

### 报告问题

1. 检查现有文档和常见问题
2. 收集相关日志信息
3. 提供重现步骤
4. 包含系统环境信息

### 贡献代码

1. Fork项目
2. 创建功能分支
3. 编写测试
4. 提交Pull Request

## 许可证

本项目使用 MIT 许可证，详见 LICENSE 文件。