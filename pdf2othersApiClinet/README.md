# PDF2others API 客户端

一个功能强大的命令行工具，用于批量转换PDF文件为Markdown、文本和图片格式。支持并发处理、断点续传、递归目录扫描等高级功能。

## 功能特性

- 🚀 **批量处理**：支持多目录批量转换PDF文件
- 🔄 **递归扫描**：可递归扫描子目录中的PDF文件
- ⚡ **并发处理**：支持多线程并发上传和下载，提高效率
- 💾 **断点续传**：支持中断后继续处理，避免重复工作
- 📁 **灵活输出**：支持平铺和结构化两种文件组织方式
- 🧭 **可控顺序**：按文件名顺序处理PDF，可选旧到新或新到旧，并支持限定最大数量
- 🎯 **格式选择**：可选择性下载Markdown、文本、图片或PDF文件
- 📊 **进度显示**：实时显示处理进度和状态
- 🔧 **错误处理**：完善的错误处理和重试机制
- 📝 **详细日志**：支持详细日志记录和调试信息

## 安装

### 方式一：从源码安装

```bash
# 克隆项目
git clone <repository-url>
cd pdf2othersApiClinet

# 安装依赖
pip install -r requirements.txt

# 安装客户端
pip install -e .
```

### 方式二：直接运行

```bash
# 克隆项目
git clone <repository-url>
cd pdf2othersApiClinet

# 安装依赖
pip install -r requirements.txt

# 直接运行
chmod +x pdf2others-client
./pdf2others-client --help
```

## 快速开始

### 基础使用

```bash
# 转换单个目录的PDF文件为Markdown和文本
./pdf2others-client \
    --api-key "your_api_key_here" \
    --api-url "http://localhost:8000" \
    -d "/path/to/pdf/files" \
    -o "/path/to/output" \
    -t "md,txt" \
    --structured
```

### 高级使用

```bash
# 递归扫描多个目录，下载所有格式，使用5个并发
./pdf2others-client \
    --api-key "your_api_key_here" \
    --api-url "http://localhost:8000" \
    -d "/path/to/pdf/files1" \
    -d "/path/to/pdf/files2" \
    --recursive \
    -o "/path/to/output" \
    -t "all" \
    --structured \
    --concurrency 5 \
    --resume \
    --verbose
```

## 命令行参数

### 必需参数

| 参数 | 说明 | 示例 |
|------|------|------|
| `--api-key` | API密钥（必需） | `--api-key "FTLb1T12DALL39kZ..."` |
| `-d, --directory` | 源目录（可多次指定） | `-d "/path/to/pdfs"` |
| `-o, --output` | 输出基础路径 | `-o "/path/to/output"` |

### 可选参数

| 参数 | 默认值 | 说明 | 示例 |
|------|--------|------|------|
| `--api-url` | `http://localhost:8000` | API服务器地址 | `--api-url "http://api.example.com"` |
| `-r, --recursive` | `False` | 递归扫描子目录 | `--recursive` |
| `-t, --types` | `md,txt` | 下载类型 | `-t "md,txt,jpg"` |
| `-p, --flat` | `False` | 平铺模式 | `--flat` |
| `-c, --structured` | `True` | 结构化模式 | `--structured` |
| `--concurrency` | `3` | 并发数 | `--concurrency 5` |
| `--order` | `old2new` | PDF文件处理顺序（`old2new`/`new2old`） | `--order new2old` |
| `--max-files` | `全部` | 最多处理的PDF数量 | `--max-files 100` |
| `--resume` | `False` | 断点续传 | `--resume` |
| `--force` | `False` | 强制重新处理 | `--force` |
| `--dry-run` | `False` | 试运行模式 | `--dry-run` |
| `--quiet` | `False` | 静默模式 | `--quiet` |
| `--verbose` | `False` | 详细模式 | `--verbose` |

### 文件类型说明

| 类型 | 说明 |
|------|------|
| `md` | Markdown格式文件 |
| `txt` | 纯文本格式文件 |
| `jpg` | 从PDF提取的图片文件 |
| `pdf` | 复制源PDF文件到输出目录 |
| `all` | 包含所有类型（md + txt + jpg + pdf） |
| `alltrans` | 包含所有转换格式（md + txt + jpg，不含原PDF） |

## 输出模式

### 结构化模式（推荐）

保持原有的目录结构：

```
output/
├── dir1/
│   ├── 4ea10fa3...-0.md
│   ├── 4ea10fa3...-0.txt
│   └── 4ea10fa3...-baccb6cb....jpg
└── dir2/
    └── subdir/
        ├── 5fb20fb4...-0.md
        └── 5fb20fb4...-0.txt
```

### 平铺模式

所有文件保存在同一目录：

```
output/
├── 4ea10fa3...-0.md
├── 4ea10fa3...-0.txt
├── 4ea10fa3...-baccb6cb....jpg
├── 5fb20fb4...-0.md
└── 5fb20fb4...-0.txt
```

## 文件命名规则

转换后的文件采用以下命名规则：

- **文档文件**：`{file_hash}-{collision_id}.{ext}`
  - 示例：`4ea10fa3f848328863dcc0521800d5bfb85ea6247de4ddeb1461a670a7d491b8-0.md`
- **图片文件**：`{file_hash}-{image_filename}.jpg`
  - 示例：`4ea10fa3f848328863dcc0521800d5bfb85ea6247de4ddeb1461a670a7d491b8-baccb6cbb5b132390903e863ac02901b6fede69dd2918fb36c9fc2c500988440.jpg`

其中：
- `file_hash`：源PDF文件的BLAKE3哈希值
- `collision_id`：冲突ID，通常为0
- `image_filename`：原始图片文件名的哈希值

## 断点续传

客户端支持断点续传功能，会在工作目录创建 `.pdf2others_state.json` 状态文件：

```json
{
  "session_id": "uuid4",
  "start_time": "2024-01-01T00:00:00Z",
  "config": {
    "api_url": "http://localhost:8000",
    "output_path": "/path/to/output",
    "types": ["md", "txt", "jpg"],
    "mode": "structured"
  },
  "tasks": {
    "file1.pdf": {
      "status": "completed",
      "file_hash": "abc123...",
      "collision_id": 0,
      "downloads": {
        "md": {"status": "completed", "path": "/output/file1.md"}
      }
    }
  }
}
```

### 使用断点续传

```bash
# 如果之前的任务被中断，使用 --resume 继续处理
./pdf2others-client \
    --api-key "your_api_key" \
    -d "/path/to/pdfs" \
    -o "/path/to/output" \
    --resume
```

## 错误处理

### 网络错误
- 自动重试最多3次
- 使用指数退避策略
- 支持超时设置（默认300秒）

### API错误
- 记录详细错误信息到日志
- 继续处理其他文件
- 在最终报告中显示失败的文件

### 文件系统错误
- 自动创建必要的目录
- 处理权限问题
- 磁盘空间检查

## 日志和调试

### 日志文件

默认会在当前目录创建 `pdf2others.log` 日志文件，包含：
- 处理进度信息
- 错误和警告信息
- API调用详情（在verbose模式下）

### 调试模式

```bash
# 启用详细日志
./pdf2others-client --verbose [其他参数...]

# 试运行模式（不实际下载文件）
./pdf2others-client --dry-run [其他参数...]

# 静默模式（只显示错误）
./pdf2others-client --quiet [其他参数...]
```

## 使用示例

### 示例1：基础转换

```bash
# 转换单个目录的PDF为Markdown和文本
./pdf2others-client \
    --api-key "FTLb1T12DALL39kZqCVoY/FiPxvcQHSCPPoooHKoYDQ" \
    --api-url "http://localhost:8000" \
    -d "/Users/john/Documents/PDFs" \
    -o "/Users/john/Output" \
    -t "md,txt"
```

### 示例2：递归扫描多目录

```bash
# 递归扫描多个目录，下载所有格式
./pdf2others-client \
    --api-key "FTLb1T12DALL39kZqCVoY/FiPxvcQHSCPPoooHKoYDQ" \
    --api-url "http://localhost:8000" \
    -d "/Users/john/Work/PDFs" \
    -d "/Users/john/Personal/PDFs" \
    --recursive \
    -o "/Users/john/AllOutput" \
    -t "all" \
    --structured
```

### 示例3：高并发处理

```bash
# 使用8个并发线程快速处理
./pdf2others-client \
    --api-key "FTLb1T12DALL39kZqCVoY/FiPxvcQHSCPPoooHKoYDQ" \
    --api-url "http://localhost:8000" \
    -d "/path/to/large/pdf/collection" \
    --recursive \
    -o "/path/to/output" \
    -t "alltrans" \
    --concurrency 8 \
    --resume \
    --verbose
```

### 示例4：平铺模式输出

```bash
# 所有文件输出到同一目录
./pdf2others-client \
    --api-key "FTLb1T12DALL39kZqCVoY/FiPxvcQHSCPPoooHKoYDQ" \
    --api-url "http://localhost:8000" \
    -d "/path/to/pdfs" \
    -o "/path/to/flat/output" \
    -t "md,txt" \
    --flat
```

### 示例5：控制扫描顺序与数量

```bash
# 仅处理最新的20个PDF文件
./pdf2others-client \
    --api-key "FTLb1T12DALL39kZqCVoY/FiPxvcQHSCPPoooHKoYDQ" \
    --api-url "http://localhost:8000" \
    -d "/path/to/pdfs" \
    -o "/path/to/output" \
    --order new2old \
    --max-files 20 \
    --structured
```

## API响应格式

客户端处理的API响应格式如下：

```json
{
  "status": "success",
  "task_id": "a38c3448-9c8e-4a0c-8e0d-93f97ee79445",
  "file_hash": "4ea10fa3f848328863dcc0521800d5bfb85ea6247de4ddeb1461a670a7d491b8",
  "collision_id": 0,
  "results": {
    "markdown": {
      "url": "http://localhost:8000/md/4ea10fa3.../0.md",
      "size": 36528
    },
    "txt": {
      "url": "http://localhost:8000/txt/4ea10fa3.../0.txt",
      "size": 31966
    }
  },
  "images": [
    {
      "filename": "baccb6cb....jpg",
      "url": "http://localhost:8000/images/4ea10fa3.../0/baccb6cb....jpg",
      "size": 11941
    }
  ]
}
```

## 故障排除

### 常见问题

1. **API密钥错误**
   ```
   错误：API调用失败 (401)
   解决：检查API密钥是否正确
   ```

2. **网络连接问题**
   ```
   错误：网络连接失败
   解决：检查API服务器地址和网络连接
   ```

3. **权限问题**
   ```
   错误：无法创建输出目录
   解决：检查输出目录的写入权限
   ```

4. **磁盘空间不足**
   ```
   错误：磁盘空间不足
   解决：清理磁盘空间或更换输出目录
   ```

### 获取帮助

```bash
# 查看帮助信息
./pdf2others-client --help

# 检查版本
./pdf2others-client --version
```

## 系统要求

- Python 3.8+
- 网络连接（访问PDF2others API服务器）
- 足够的磁盘空间存储转换结果

## 许可证

MIT License

## 贡献

欢迎提交Issue和Pull Request来改进这个工具。

## 更新日志

### v1.0.0
- 初始版本发布
- 支持基础PDF转换功能
- 支持并发处理和断点续传
- 支持多种输出格式和模式
