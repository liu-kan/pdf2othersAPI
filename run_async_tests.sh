#!/bin/bash

# 异步任务系统测试脚本

set -e

echo "=== PDF2OthersAPI 异步任务系统测试 ==="
echo

# 检查测试环境
if ! command -v pytest &> /dev/null; then
    echo "安装pytest..."
    pip install pytest pytest-asyncio pytest-mock httpx
fi

# 运行特定的异步任务相关测试
echo "1. 运行队列管理器测试..."
python -m pytest tests/test_queue_manager.py -v

echo
echo "2. 运行进程池测试..."
python -m pytest tests/test_process_pool.py -v

echo
echo "3. 运行异步转换API测试..."
python -m pytest tests/test_async_convert_api.py -v

echo
echo "4. 运行现有相关测试..."
python -m pytest tests/test_hash_utils.py -v
python -m pytest tests/test_file_utils.py -v

echo
echo "=== 测试完成 ==="