"""数据模式包"""
from .file_record import (
    FileRecordBase,
    FileRecordCreate,
    FileRecordUpdate,
    FileRecordResponse,
    FileListResponse,
    FileSearchParams
)
from .convert_request import (
    OutputFormat,
    ConvertRequest,
    FileInfo,
    ConvertResult,
    ConvertResponse,
    ConvertErrorResponse,
    TaskStatus,
    TaskStatusResponse,
    HealthCheckResponse,
    UploadLimits,
    SystemInfo,
    ValidationError,
    APIError
)
from .async_task import (
    TaskStatus as AsyncTaskStatus,
    JobStatus,
    SubmitResponse,
    ProgressInfo,
    ConversionResults,
    StatusResponse,
    TaskSubmitRequest
)

__all__ = [
    # 文件记录相关
    "FileRecordBase",
    "FileRecordCreate",
    "FileRecordUpdate", 
    "FileRecordResponse",
    "FileListResponse",
    "FileSearchParams",
    
    # 转换请求相关
    "OutputFormat",
    "ConvertRequest",
    "FileInfo",
    "ConvertResult",
    "ConvertResponse",
    "ConvertErrorResponse",
    "TaskStatus",
    "TaskStatusResponse",
    "HealthCheckResponse",
    "UploadLimits",
    "SystemInfo",
    "ValidationError",
    "APIError",
    
    # 异步任务相关
    "AsyncTaskStatus",
    "JobStatus",
    "SubmitResponse",
    "ProgressInfo",
    "ConversionResults",
    "StatusResponse",
    "TaskSubmitRequest"
]