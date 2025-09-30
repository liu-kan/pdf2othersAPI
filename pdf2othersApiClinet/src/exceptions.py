"""
自定义异常类
"""


class PDF2othersClientError(Exception):
    """客户端基础异常"""
    pass


class APIError(PDF2othersClientError):
    """API调用异常"""
    def __init__(self, message, status_code=None, response_data=None):
        super().__init__(message)
        self.status_code = status_code
        self.response_data = response_data


class NetworkError(PDF2othersClientError):
    """网络异常"""
    pass


class FileSystemError(PDF2othersClientError):
    """文件系统异常"""
    pass


class ConfigurationError(PDF2othersClientError):
    """配置异常"""
    pass


class ValidationError(PDF2othersClientError):
    """数据验证异常"""
    pass


class ProcessingError(PDF2othersClientError):
    """处理过程异常"""
    pass


class DownloadError(PDF2othersClientError):
    """下载异常"""
    pass


class StateError(PDF2othersClientError):
    """状态管理异常"""
    pass