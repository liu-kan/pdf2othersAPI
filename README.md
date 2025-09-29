# pdf2othersAPI

基于 FastAPI 的 PDF 转换服务，支持将 PDF 文件转换为 Markdown 和 TXT 格式。

## 🚀 功能特性

- **PDF 转 Markdown**: 使用 MinerU 技术进行高质量转换
- **Markdown 转 TXT**: 使用 Pandoc 进行格式转换
- **文件去重**: 基于 BLAKE3/SHA256 哈希的重复检测
- **碰撞处理**: 自动处理哈希碰撞，确保文件安全存储
- **异步处理**: 支持大文件的异步转换
- **RESTful API**: 完整的 REST API 接口
- **静态文件服务**: 提供转换后文件的下载服务

## 📋 系统要求

- Python 3.8+
- PostgreSQL 数据库
- Pandoc
- MinerU vLLM 后端服务

## 🛠 快速安装

### 1. 克隆项目

```bash
git clone <repository-url>
cd pdf2othersAPI
```

### 2. 运行安装脚本

```bash
python3 setup.py
```

### 3. 配置环境

编辑 `.env` 文件，设置必要的配置：

```env
# vLLM 后端配置
VLLM_API_KEY=your_vllm_api_key
VLLM_API_URL=http://localhost:38800

# 数据库配置
DB_PASSWORD=your_db_password
SECRET_KEY=your_secret_key

# 其他配置...
```

### 4. 启动服务

```bash
python3 main.py
```

## 📖 API 文档

启动服务后，访问以下地址查看 API 文档：

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## 🔧 主要端点

### 转换 PDF

```bash
curl -X POST "http://localhost:8000/api/v1/convert" \
  -F "file=@document.pdf" \
  -F "output_format=both"
```

### 下载转换结果

```bash
# 下载 Markdown
curl "http://localhost:8000/md/{hash}/{collision_id}.md"

# 下载 TXT
curl "http://localhost:8000/txt/{hash}/{collision_id}.txt"

# 下载图片
curl "http://localhost:8000/images/{hash}/{collision_id}/{filename}"
```

### 健康检查

```bash
curl "http://localhost:8000/health"
```

## 🏗 架构设计

```
客户端应用
    ↓
FastAPI 服务层
    ↓
┌─────────────────┬─────────────────┬─────────────────┐
│  文件上传处理   │  哈希管理模块   │  PDF转换模块    │
└─────────────────┴─────────────────┴─────────────────┘
    ↓                    ↓                    ↓
文件存储系统        PostgreSQL数据库      MinerU + Pandoc
```

## 📂 项目结构

```
pdf2othersAPI/
├── app/                    # 应用主包
│   ├── api/               # API 路由
│   ├── core/              # 核心功能
│   ├── models/            # 数据模型
│   ├── schemas/           # Pydantic 模式
│   ├── middleware/        # 中间件
│   ├── config.py         # 配置管理
│   └── database.py       # 数据库连接
├── tests/                 # 测试文件
├── tools/                 # 工具脚本
├── main.py               # 应用入口
├── requirements.txt      # Python 依赖
├── setup.py             # 安装脚本
└── README.md            # 项目文档
```

## 🧪 运行测试

```bash
# 运行所有测试
pytest

# 运行特定测试
pytest tests/test_hash_utils.py

# 生成覆盖率报告
pytest --cov=app tests/
```

## 🔧 配置说明

### 环境变量

| 变量名 | 描述 | 默认值 |
|--------|------|--------|
| `VLLM_API_KEY` | vLLM API 密钥 | 必需 |
| `VLLM_API_URL` | vLLM 服务地址 | `http://localhost:38800` |
| `DB_PASSWORD` | 数据库密码 | 必需 |
| `SECRET_KEY` | 应用密钥 | 必需 |
| `PDFs_PATH` | 文件存储路径 | `/var/lib/pdf2others/storage` |
| `TMP_TRS_DIR` | 临时目录 | `/tmp/pdf2others` |
| `MAX_FILE_SIZE_MB` | 最大文件大小 | `100` |

### vLLM 后端启动

```bash
vllm serve MinerU2.5-2509-1.2B \
  --host 0.0.0.0 \
  --port 38800 \
  --tensor-parallel-size 1 \
  --gpu-memory-utilization 0.9 \
  --logits-processors mineru_vl_utils:MinerULogitsProcessor
```

## 🐛 故障排除

### 常见问题

1. **MinerU 转换失败**
   - 检查 vLLM 服务是否运行
   - 验证 API 密钥和地址配置

2. **Pandoc 未找到**
   - 安装 Pandoc: `brew install pandoc` (macOS) 或 `apt-get install pandoc` (Linux)

3. **数据库连接失败**
   - 检查 PostgreSQL 服务状态
   - 验证数据库配置

4. **文件上传失败**
   - 检查文件大小限制
   - 验证文件格式（仅支持 PDF）

### 日志查看

```bash
# 查看应用日志
tail -f logs/app.log

# 查看错误日志
tail -f logs/error.log
```

## 🤝 贡献指南

1. Fork 项目
2. 创建功能分支 (`git checkout -b feature/amazing-feature`)
3. 提交更改 (`git commit -m 'Add amazing feature'`)
4. 推送到分支 (`git push origin feature/amazing-feature`)
5. 创建 Pull Request

## 📄 许可证

本项目基于 AGPL 许可证开源。详见 [LICENSE](LICENSE) 文件。

## 🆘 支持

如有问题或建议，请创建 Issue 或联系项目维护者。