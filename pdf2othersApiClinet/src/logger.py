"""
日志管理模块
"""

import logging
import structlog
from pathlib import Path
from typing import Optional
from config import ClientConfig


def setup_logging(config: ClientConfig) -> structlog.stdlib.BoundLogger:
    """设置日志系统"""
    
    # 确定日志级别
    if config.quiet:
        level = logging.ERROR
    elif config.verbose:
        level = logging.DEBUG
    else:
        level = logging.INFO
    
    # 确保日志文件目录存在
    log_path = Path(config.log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    
    # 配置标准库日志
    logging.basicConfig(
        level=level,
        format="%(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(config.log_file, encoding='utf-8')
        ]
    )
    
    # 配置structlog
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_log_level,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )
    
    return structlog.get_logger("pdf2others_client")


class ProgressLogger:
    """进度日志记录器"""
    
    def __init__(self, logger: structlog.stdlib.BoundLogger, quiet: bool = False):
        self.logger = logger
        self.quiet = quiet
    
    def info(self, message: str, **kwargs):
        """信息日志"""
        if not self.quiet:
            self.logger.info(message, **kwargs)
    
    def error(self, message: str, **kwargs):
        """错误日志"""
        self.logger.error(message, **kwargs)
    
    def warning(self, message: str, **kwargs):
        """警告日志"""
        if not self.quiet:
            self.logger.warning(message, **kwargs)
    
    def debug(self, message: str, **kwargs):
        """调试日志"""
        self.logger.debug(message, **kwargs)
    
    def success(self, message: str, **kwargs):
        """成功日志"""
        if not self.quiet:
            self.logger.info(f"✅ {message}", **kwargs)
    
    def failure(self, message: str, **kwargs):
        """失败日志"""
        self.logger.error(f"❌ {message}", **kwargs)
    
    def processing(self, message: str, **kwargs):
        """处理中日志"""
        if not self.quiet:
            self.logger.info(f"🔄 {message}", **kwargs)


class FileLogger:
    """文件操作日志记录器"""
    
    def __init__(self, progress_logger: ProgressLogger):
        self.logger = progress_logger
    
    def scan_start(self, directories: list, recursive: bool):
        """开始扫描日志"""
        mode = "递归" if recursive else "非递归"
        self.logger.info(f"开始{mode}扫描PDF文件", 
                        directories=directories, 
                        recursive=recursive)
    
    def scan_complete(self, total_files: int, directories: list):
        """扫描完成日志"""
        self.logger.success(f"扫描完成，发现 {total_files} 个PDF文件", 
                           total_files=total_files,
                           directories=directories)
    
    def conversion_start(self, pdf_path: str, types: list):
        """开始转换日志"""
        self.logger.processing(f"开始转换 {pdf_path}", 
                              file_path=pdf_path, 
                              output_types=types)
    
    def conversion_success(self, pdf_path: str, file_hash: str, types: list):
        """转换成功日志"""
        self.logger.success(f"转换成功 {pdf_path}", 
                           file_path=pdf_path,
                           file_hash=file_hash[:8] + "...",
                           output_types=types)
    
    def conversion_failed(self, pdf_path: str, error: str):
        """转换失败日志"""
        self.logger.failure(f"转换失败 {pdf_path}: {error}", 
                           file_path=pdf_path, 
                           error=error)
    
    def download_start(self, url: str, local_path: str):
        """开始下载日志"""
        self.logger.debug(f"开始下载 {url}", 
                         url=url, 
                         local_path=local_path)
    
    def download_success(self, url: str, local_path: str, size: int):
        """下载成功日志"""
        self.logger.debug(f"下载完成 {local_path} ({size} bytes)", 
                         url=url, 
                         local_path=local_path, 
                         size=size)
    
    def download_failed(self, url: str, local_path: str, error: str):
        """下载失败日志"""
        self.logger.error(f"下载失败 {url}: {error}", 
                         url=url, 
                         local_path=local_path, 
                         error=error)
    
    def state_save(self, state_file: str, total_tasks: int, completed: int):
        """状态保存日志"""
        self.logger.debug(f"保存状态到 {state_file}", 
                         state_file=state_file,
                         total_tasks=total_tasks,
                         completed=completed)
    
    def state_load(self, state_file: str, total_tasks: int, pending: int):
        """状态加载日志"""
        self.logger.info(f"从 {state_file} 加载状态，待处理任务: {pending}/{total_tasks}", 
                        state_file=state_file,
                        total_tasks=total_tasks,
                        pending=pending)


class APILogger:
    """API调用日志记录器"""
    
    def __init__(self, progress_logger: ProgressLogger):
        self.logger = progress_logger
    
    def request_start(self, method: str, url: str, file_size: int = None):
        """API请求开始日志"""
        extra = {"method": method, "url": url}
        if file_size:
            extra["file_size"] = file_size
            self.logger.debug(f"发送 {method} 请求到 {url} (文件大小: {file_size} bytes)", **extra)
        else:
            self.logger.debug(f"发送 {method} 请求到 {url}", **extra)
    
    def request_success(self, method: str, url: str, status_code: int, response_time: float):
        """API请求成功日志"""
        self.logger.debug(f"{method} {url} 成功 ({status_code}) - {response_time:.2f}s", 
                         method=method, 
                         url=url, 
                         status_code=status_code, 
                         response_time=response_time)
    
    def request_failed(self, method: str, url: str, status_code: int, error: str, retry_count: int = 0):
        """API请求失败日志"""
        retry_info = f" (重试 {retry_count})" if retry_count > 0 else ""
        self.logger.warning(f"{method} {url} 失败 ({status_code}){retry_info}: {error}", 
                           method=method, 
                           url=url, 
                           status_code=status_code, 
                           error=error, 
                           retry_count=retry_count)
    
    def retry_attempt(self, method: str, url: str, attempt: int, max_attempts: int, delay: float):
        """重试尝试日志"""
        self.logger.info(f"重试 {method} {url} ({attempt}/{max_attempts})，等待 {delay:.1f}s", 
                        method=method, 
                        url=url, 
                        attempt=attempt, 
                        max_attempts=max_attempts, 
                        delay=delay)


def create_loggers(config: ClientConfig) -> tuple[ProgressLogger, FileLogger, APILogger]:
    """创建所有日志记录器"""
    base_logger = setup_logging(config)
    progress_logger = ProgressLogger(base_logger, config.quiet)
    file_logger = FileLogger(progress_logger)
    api_logger = APILogger(progress_logger)
    
    return progress_logger, file_logger, api_logger