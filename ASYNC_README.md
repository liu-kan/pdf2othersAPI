# PDF转换任务状态轮询机制

## 概述

本系统实现了从同步处理模式到异步任务轮询模式的改造，解决了PDF转换过程中MinerU处理大文件时的长时间等待问题。用户通过两阶段API调用完成文件转换：第一阶段提交任务并获取轮询参数，第二阶段通过轮询获取处理结果。

## 新增功能

### 🔄 异步任务处理
- **独立进程池**: 使用multiprocessing实现的后台处理服务
- **混合队列系统**: FIFO内存队列结合数据库持久化
- **任务状态追踪**: 实时进度监控和状态管理
- **智能负载均衡**: 根据队列负载自动调节存储策略

### 📊 任务状态管理
- **五种任务状态**: PENDING、IN_PROGRESS、COMPLETED、FAILED、CANCELLED
- **进度跟踪**: 实时显示处理步骤和完成百分比
- **时间估算**: 基于当前进度估算剩余完成时间
- **错误处理**: 详细的错误信息和重试机制

### 🔍 哈希碰撞处理
- **智能去重**: BLAKE3和SHA256双重哈希验证
- **碰撞解决**: 自动处理哈希冲突并分配collision_id
- **事务安全**: 支持并发环境下的安全文件创建

## API端点

### 1. 任务提交 API

```http
POST /api/v1/convert/submit
Content-Type: multipart/form-data

file: PDF文件 (required)
output_format: md|txt|both (optional, default: both)
```

**响应示例:**
```json
{
  "status": "accepted",
  "file_hash": "abc123...",
  "collision_id": 0,
  "check_interval_seconds": 10,
  "message": "文件已接收，任务已启动",
  "task_id": "task_uuid_123",
  "created_at": "2024-01-01T10:00:00Z"
}
```

**状态说明:**
- `accepted`: 新任务已接受并加入队列
- `existing_pending`: 文件正在处理中
- `existing_completed`: 文件已处理完成
- `collision_resolved`: 哈希碰撞已解决

### 2. 状态查询 API

```http
GET /api/v1/convert/status?hash={file_hash}&cid={collision_id}
```

**响应示例 (进行中):**
```json
{
  "status": "in_progress",
  "file_hash": "abc123...",
  "collision_id": 0,
  "check_interval_seconds": 10,
  "progress": {
    "current_step": "PDF转Markdown",
    "total_steps": 2,
    "completed_steps": 1,
    "percentage": 50.0
  },
  "estimated_completion": "2024-01-01T10:05:00Z",
  "task_id": "task_uuid_123"
}
```

**响应示例 (已完成):**
```json
{
  "status": "completed",
  "file_hash": "abc123...",
  "collision_id": 0,
  "check_interval_seconds": 0,
  "results": {
    "markdown": {
      "url": "http://localhost:8000/md/abc123.../0.md",
      "size": 1024
    },
    "txt": {
      "url": "http://localhost:8000/txt/abc123.../0.txt",
      "size": 512
    },
    "images": [
      {
        "filename": "image1.png",
        "url": "http://localhost:8000/images/abc123.../0/image1.png",
        "size": 2048
      }
    ]
  }
}
```

## 系统架构

### 核心组件

1. **HybridQueueManager**: 混合队列管理器
   - 内存队列: 快速访问，容量有限
   - 数据库队列: 持久化存储，无限容量
   - 自动切换: 根据负载智能选择存储方式

2. **ProcessPool**: 独立进程池
   - 多进程并行: 避免GIL限制
   - 错误隔离: 单个进程失败不影响整体
   - 自动重启: 异常进程自动重新创建

3. **ProcessingWorker**: 任务处理工作进程
   - 任务获取: 从队列获取待处理任务
   - 转换执行: 调用MinerU和Pandoc进行转换
   - 状态更新: 实时更新任务进度和状态

### 数据模型

#### JobsQueue 表
```sql
CREATE TABLE jobs_queue (
    id BIGSERIAL PRIMARY KEY,
    file_hash VARCHAR(64) NOT NULL,
    collision_id INTEGER NOT NULL DEFAULT 0,
    job_type VARCHAR(50) NOT NULL,
    priority INTEGER NOT NULL DEFAULT 100,
    is_processed BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    processed_at TIMESTAMP WITH TIME ZONE
);
```

#### ProcessingJob 表扩展
```sql
-- 新增字段
ALTER TABLE processing_jobs 
ADD COLUMN task_id VARCHAR(64);

CREATE INDEX idx_processing_jobs_task_id 
ON processing_jobs (task_id);
```

## 配置参数

### 环境变量

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| `VLLM_PARALLEL_SIZE` | 4 | 处理进程池大小 |
| `QUEUE_SIZE` | 4096 | 内存队列最大容量 |
| `PROCEED_TIMEOUT` | 1800 | 任务超时时间(秒) |
| `TASK_CHECK_INTERVAL` | 10 | 默认轮询间隔(秒) |
| `MAX_RETRY_ATTEMPTS` | 3 | 最大重试次数 |

### 队列管理策略

| 队列状态 | 阈值 | 行为 |
|----------|------|------|
| 低负载 | < 50% | 新任务进入内存队列 |
| 中负载 | 50% - 80% | 新任务进入内存队列 |
| 高负载 | > 80% | 新任务进入数据库队列 |
| 回填 | < 50% | 从数据库回填内存队列 |

## 部署指南

### 1. 环境准备

```bash
# 克隆项目
git clone <repository_url>
cd pdf2othersAPI

# 创建虚拟环境
python3 -m venv venv
source venv/bin/activate

# 安装依赖
pip install -r requirements.txt
```

### 2. 配置环境

创建 `.env` 文件：
```bash
# 数据库配置
DB_PASSWORD=your_password
DB_HOST=localhost
DB_PORT=5432
DB_NAME=pdf2others

# vLLM配置
VLLM_API_KEY=your_vllm_api_key
VLLM_API_URL=http://localhost:38800

# 安全配置
SECRET_KEY=your_secret_key

# 异步任务配置
VLLM_PARALLEL_SIZE=4
QUEUE_SIZE=4096
PROCEED_TIMEOUT=1800
TASK_CHECK_INTERVAL=10
```

### 3. 数据库迁移

```bash
# 运行数据库迁移
python migrate_jobs_queue.py
python migrate_task_id.py
```

### 4. 启动服务

```bash
# 使用启动脚本
./start_async.sh

# 或手动启动
python main.py
```

### 5. 验证部署

```bash
# 检查健康状态
curl http://localhost:8000/health

# 查看API文档
# 访问 http://localhost:8000/docs
```

## 使用示例

### 客户端轮询示例

```python
import requests
import time
import json

# 1. 提交任务
def submit_task(file_path):
    with open(file_path, 'rb') as f:
        files = {'file': f}
        data = {'output_format': 'both'}
        
        response = requests.post(
            'http://localhost:8000/api/v1/convert/submit',
            files=files,
            data=data,
            headers={'X-API-Key': 'your_api_key'}
        )
        
        return response.json()

# 2. 轮询状态
def poll_status(file_hash, collision_id, max_wait=3600):
    start_time = time.time()
    
    while time.time() - start_time < max_wait:
        response = requests.get(
            'http://localhost:8000/api/v1/convert/status',
            params={'hash': file_hash, 'cid': collision_id},
            headers={'X-API-Key': 'your_api_key'}
        )
        
        data = response.json()
        status = data['status']
        
        print(f"状态: {status}")
        
        if status == 'completed':
            print("转换完成！")
            return data['results']
        elif status == 'failed':
            print(f"转换失败: {data.get('error_message', '未知错误')}")
            return None
        elif status == 'in_progress':
            progress = data.get('progress', {})
            print(f"进度: {progress.get('percentage', 0):.1f}%")
        
        # 等待建议的轮询间隔
        time.sleep(data['check_interval_seconds'])
    
    print("等待超时")
    return None

# 使用示例
if __name__ == "__main__":
    # 提交任务
    result = submit_task("example.pdf")
    print("任务提交结果:", json.dumps(result, indent=2, ensure_ascii=False))
    
    if result['status'] in ['accepted', 'existing_pending']:
        # 轮询状态
        final_result = poll_status(
            result['file_hash'], 
            result['collision_id']
        )
        
        if final_result:
            print("最终结果:", json.dumps(final_result, indent=2, ensure_ascii=False))
```

### JavaScript/TypeScript示例

```typescript
interface SubmitResponse {
  status: string;
  file_hash: string;
  collision_id: number;
  check_interval_seconds: number;
  message: string;
  task_id: string;
  created_at: string;
}

interface StatusResponse {
  status: string;
  file_hash: string;
  collision_id: number;
  check_interval_seconds: number;
  progress?: {
    current_step: string;
    total_steps: number;
    completed_steps: number;
    percentage: number;
  };
  results?: {
    markdown?: { url: string; size: number };
    txt?: { url: string; size: number };
    images: Array<{ filename: string; url: string; size: number }>;
  };
  error_message?: string;
}

class PDF2OthersClient {
  constructor(private baseUrl: string, private apiKey: string) {}

  async submitTask(file: File, outputFormat: string = 'both'): Promise<SubmitResponse> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('output_format', outputFormat);

    const response = await fetch(`${this.baseUrl}/api/v1/convert/submit`, {
      method: 'POST',
      headers: {
        'X-API-Key': this.apiKey
      },
      body: formData
    });

    return await response.json();
  }

  async getStatus(fileHash: string, collisionId: number): Promise<StatusResponse> {
    const params = new URLSearchParams({
      hash: fileHash,
      cid: collisionId.toString()
    });

    const response = await fetch(`${this.baseUrl}/api/v1/convert/status?${params}`, {
      headers: {
        'X-API-Key': this.apiKey
      }
    });

    return await response.json();
  }

  async pollUntilComplete(
    fileHash: string, 
    collisionId: number, 
    onProgress?: (progress: any) => void,
    maxWaitMs: number = 3600000
  ): Promise<StatusResponse | null> {
    const startTime = Date.now();

    while (Date.now() - startTime < maxWaitMs) {
      const status = await this.getStatus(fileHash, collisionId);

      if (status.status === 'completed') {
        return status;
      } else if (status.status === 'failed') {
        throw new Error(`转换失败: ${status.error_message}`);
      } else if (status.status === 'in_progress' && onProgress && status.progress) {
        onProgress(status.progress);
      }

      await new Promise(resolve => 
        setTimeout(resolve, status.check_interval_seconds * 1000)
      );
    }

    throw new Error('等待超时');
  }
}

// 使用示例
const client = new PDF2OthersClient('http://localhost:8000', 'your_api_key');

// 在文件上传处理中
async function handleFileUpload(file: File) {
  try {
    const submitResult = await client.submitTask(file);
    console.log('任务提交成功:', submitResult);

    const finalResult = await client.pollUntilComplete(
      submitResult.file_hash,
      submitResult.collision_id,
      (progress) => {
        console.log(`进度: ${progress.percentage.toFixed(1)}% - ${progress.current_step}`);
      }
    );

    console.log('转换完成:', finalResult?.results);
  } catch (error) {
    console.error('转换失败:', error);
  }
}
```

## 监控和维护

### 系统监控

1. **队列状态监控**
```bash
# 获取队列状态（需要实现管理接口）
curl -H "X-API-Key: admin_key" http://localhost:8000/admin/queue/status
```

2. **进程池状态监控**
```bash
# 检查进程状态
ps aux | grep ProcessingWorker
```

3. **数据库监控**
```sql
-- 查看队列积压
SELECT COUNT(*) FROM jobs_queue WHERE is_processed = false;

-- 查看处理中的任务
SELECT COUNT(*) FROM processing_jobs WHERE status = 'in_progress';

-- 查看失败任务
SELECT COUNT(*) FROM processing_jobs WHERE status = 'failed';
```

### 维护操作

1. **清理旧任务**
```sql
-- 清理7天前的已完成队列任务
DELETE FROM jobs_queue 
WHERE is_processed = true 
AND processed_at < NOW() - INTERVAL '7 days';
```

2. **重启失败任务**
```sql
-- 将超时任务标记为失败
UPDATE processing_jobs 
SET status = 'failed', 
    error_message = 'Task timeout'
WHERE status = 'in_progress' 
AND started_at < NOW() - INTERVAL '30 minutes';
```

3. **清理临时文件**
```bash
# 清理超过24小时的临时文件
find /tmp/pdf2others -type f -mtime +1 -delete
```

## 故障排除

### 常见问题

1. **队列积压严重**
   - 检查进程池状态
   - 增加并行进程数量
   - 检查外部服务（MinerU、Pandoc）状态

2. **任务长时间pending**
   - 检查队列管理器状态
   - 验证数据库连接
   - 检查进程池日志

3. **转换失败率高**
   - 检查MinerU服务状态
   - 验证Pandoc安装
   - 查看详细错误日志

4. **内存使用过高**
   - 调整队列大小配置
   - 减少并行进程数量
   - 实施更频繁的清理策略

### 日志分析

系统使用结构化日志，主要日志类别：

- `task_progress`: 任务处理进度
- `queue_manager`: 队列操作
- `process_pool`: 进程池状态
- `conversion`: 转换操作详情

查看日志：
```bash
# 查看任务处理日志
tail -f logs/async_tasks.log | grep task_progress

# 查看队列操作日志
tail -f logs/async_tasks.log | grep queue_manager
```

## 性能优化

### 配置调优

1. **进程池大小**: 根据CPU核数和内存容量调整
2. **队列容量**: 平衡内存使用和响应速度
3. **轮询间隔**: 根据平均处理时间调整
4. **超时时间**: 根据文件大小和处理复杂度设置

### 性能监控

- 队列吞吐量: 每分钟处理任务数
- 平均处理时间: 不同文件大小的处理时长
- 资源使用率: CPU、内存、磁盘使用情况
- 错误率: 失败任务占比

## 安全考虑

1. **API认证**: 所有端点都需要有效的API密钥
2. **文件验证**: 严格验证上传文件格式和大小
3. **路径安全**: 防止路径遍历攻击
4. **资源限制**: 限制并发任务数和文件大小
5. **日志安全**: 避免敏感信息泄露到日志

## 测试

运行测试：
```bash
# 运行异步任务相关测试
./run_async_tests.sh

# 运行所有测试
python -m pytest tests/ -v
```

测试覆盖范围：
- 队列管理功能
- 进程池操作
- API端点
- 错误处理
- 并发安全

## 总结

PDF转换任务状态轮询机制成功实现了：

✅ **异步处理**: 解决长时间等待问题  
✅ **任务队列**: 支持高并发和负载均衡  
✅ **状态监控**: 实时跟踪处理进度  
✅ **错误处理**: 完善的异常处理和重试机制  
✅ **扩展性**: 易于扩展和配置  
✅ **稳定性**: 多进程隔离和自动恢复  

该系统为用户提供了更好的体验，同时提高了系统的可靠性和可扩展性。