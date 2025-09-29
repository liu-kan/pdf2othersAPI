"""
异步任务专用的错误处理和异常类
"""
from typing import Optional, Dict, Any


class AsyncTaskError(Exception):
    """异步任务基础异常"""
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        self.message = message
        self.details = details or {}
        super().__init__(self.message)


class TaskSubmissionError(AsyncTaskError):
    """任务提交失败异常"""
    pass


class TaskProcessingError(AsyncTaskError):
    """任务处理失败异常"""
    pass


class QueueError(AsyncTaskError):
    """队列操作失败异常"""
    pass


class ProcessPoolError(AsyncTaskError):
    """进程池操作失败异常"""
    pass


class FileHashCollisionError(AsyncTaskError):
    """文件哈希碰撞处理失败异常"""
    def __init__(self, message: str, blake3_hash: str, collision_attempts: int = 0):
        self.blake3_hash = blake3_hash
        self.collision_attempts = collision_attempts
        details = {
            "blake3_hash": blake3_hash,
            "collision_attempts": collision_attempts
        }
        super().__init__(message, details)


class TaskTimeoutError(AsyncTaskError):
    """任务超时异常"""
    def __init__(self, message: str, timeout_seconds: int):
        self.timeout_seconds = timeout_seconds
        details = {"timeout_seconds": timeout_seconds}
        super().__init__(message, details)


class ConversionError(AsyncTaskError):
    """文件转换失败异常"""
    def __init__(self, message: str, conversion_type: str, file_path: str = None):
        self.conversion_type = conversion_type
        self.file_path = file_path
        details = {
            "conversion_type": conversion_type,
            "file_path": file_path
        }
        super().__init__(message, details)