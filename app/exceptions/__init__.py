"""
异常包
"""
from .async_task_exceptions import (
    AsyncTaskError,
    TaskSubmissionError,
    TaskProcessingError,
    QueueError,
    ProcessPoolError,
    FileHashCollisionError,
    TaskTimeoutError,
    ConversionError
)

__all__ = [
    "AsyncTaskError",
    "TaskSubmissionError",
    "TaskProcessingError",
    "QueueError",
    "ProcessPoolError",
    "FileHashCollisionError",
    "TaskTimeoutError",
    "ConversionError"
]