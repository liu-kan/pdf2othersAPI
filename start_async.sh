#!/bin/bash

# PDF转换任务状态轮询机制启动脚本

set -e

echo "=== PDF2OthersAPI 异步任务系统启动脚本 ==="
echo

# 检查Python环境
if ! command -v python3 &> /dev/null; then
    echo "错误: 未找到Python3，请确保已安装Python 3.8+"
    exit 1
fi

# 检查当前目录
if [ ! -f "main.py" ]; then
    echo "错误: 请在项目根目录运行此脚本"
    exit 1
fi

# 检查虚拟环境
if [ -z "$VIRTUAL_ENV" ]; then
    echo "警告: 未检测到虚拟环境，建议在虚拟环境中运行"
    read -p "是否继续? (y/N): " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 1
    fi
fi

# 检查环境变量文件
if [ ! -f ".env" ]; then
    echo "错误: 未找到.env文件，请创建并配置必要的环境变量"
    echo "必需的环境变量包括:"
    echo "- DB_PASSWORD"
    echo "- VLLM_API_KEY"
    echo "- SECRET_KEY"
    echo "- VLLM_PARALLEL_SIZE (可选，默认4)"
    echo "- QUEUE_SIZE (可选，默认4096)"
    exit 1
fi

# 加载环境变量配置
set -a
source .env
set +a

# 安装依赖
echo "1. 检查并安装依赖..."
pip install -r requirements.txt --quiet

echo "2. 运行数据库迁移..."

# 运行JobsQueue表迁移
echo "   - 创建JobsQueue表..."
python migrate_jobs_queue.py

# 运行ProcessingJob表更新
echo "   - 更新ProcessingJob表..."
python migrate_task_id.py

echo "3. 启动应用服务..."

# 设置默认配置
export VLLM_PARALLEL_SIZE=${VLLM_PARALLEL_SIZE:-4}
export QUEUE_SIZE=${QUEUE_SIZE:-4096}
export PROCEED_TIMEOUT=${PROCEED_TIMEOUT:-1800}
export TASK_CHECK_INTERVAL=${TASK_CHECK_INTERVAL:-10}

echo "   配置信息:"
echo "   - 并行处理进程数: $VLLM_PARALLEL_SIZE"
echo "   - 队列容量: $QUEUE_SIZE"
echo "   - 任务超时时间: $PROCEED_TIMEOUT 秒"
echo "   - 轮询间隔: $TASK_CHECK_INTERVAL 秒"
echo

# 启动应用
echo "4. 启动FastAPI应用..."
echo "   访问地址: http://localhost:8000"
echo "   API文档: http://localhost:8000/docs"
echo "   新的异步API:"
echo "   - POST /api/v1/convert/submit - 提交转换任务"
echo "   - GET /api/v1/convert/status - 查询任务状态"
echo

echo "启动中..."
python main.py
