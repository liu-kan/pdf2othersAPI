"""
异步任务日志配置
"""
import sys
from pathlib import Path
from typing import Dict, Any

import structlog
from structlog.stdlib import LoggerFactory


def configure_async_task_logging(log_level: str = "INFO", log_dir: Path = None):
    """配置异步任务的结构化日志"""
    
    # 基础处理器
    processors = [
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        # 添加任务相关的上下文信息
        add_task_context,
    ]
    
    # 根据环境选择渲染器
    if sys.stderr.isatty():
        # 终端环境，使用彩色输出
        processors.append(structlog.dev.ConsoleRenderer())
    else:
        # 生产环境，使用JSON格式
        processors.append(structlog.processors.JSONRenderer())
    
    # 配置structlog
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=LoggerFactory(),
        context_class=dict,
        cache_logger_on_first_use=True,
    )
    
    # 如果指定了日志目录，配置文件日志
    if log_dir:
        setup_file_logging(log_dir, log_level)


def add_task_context(logger, method_name: str, event_dict: Dict[str, Any]) -> Dict[str, Any]:
    """添加任务相关的上下文信息"""
    # 如果事件字典中包含任务相关信息，进行格式化
    if "file_hash" in event_dict and len(event_dict["file_hash"]) > 8:
        event_dict["file_hash_short"] = event_dict["file_hash"][:8] + "..."
    
    if "task_id" in event_dict:
        event_dict["task"] = event_dict["task_id"]
    
    if "worker_id" in event_dict:
        event_dict["worker"] = f"worker-{event_dict['worker_id']}"
    
    return event_dict


def setup_file_logging(log_dir: Path, log_level: str):
    """设置文件日志"""
    import logging
    import logging.handlers
    
    log_dir.mkdir(parents=True, exist_ok=True)
    
    # 创建文件处理器
    file_handler = logging.handlers.RotatingFileHandler(
        log_dir / "async_tasks.log",
        maxBytes=50 * 1024 * 1024,  # 50MB
        backupCount=5
    )
    
    # 设置格式
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    file_handler.setFormatter(formatter)
    
    # 获取根日志器并添加处理器
    root_logger = logging.getLogger()
    root_logger.addHandler(file_handler)
    root_logger.setLevel(getattr(logging, log_level.upper()))


def get_task_logger(name: str, **bind_context) -> structlog.BoundLogger:
    """获取绑定了上下文的任务日志器"""
    logger = structlog.get_logger(name)
    if bind_context:
        logger = logger.bind(**bind_context)
    return logger


class TaskProgressLogger:
    """任务进度日志器"""
    
    def __init__(self, task_id: str, worker_id: int = None):
        self.task_id = task_id
        self.worker_id = worker_id
        
        bind_context = {"task_id": task_id}
        if worker_id is not None:
            bind_context["worker_id"] = worker_id
            
        self.logger = get_task_logger("task_progress", **bind_context)
    
    def log_start(self, file_hash: str, collision_id: int, job_type: str):
        """记录任务开始"""
        self.logger.info(
            "Task started",
            file_hash=file_hash,
            collision_id=collision_id,
            job_type=job_type,
            stage="start"
        )
    
    def log_progress(self, step: str, current: int, total: int, details: Dict[str, Any] = None):
        """记录任务进度"""
        percentage = (current / total * 100) if total > 0 else 0
        
        log_data = {
            "step": step,
            "current": current,
            "total": total,
            "percentage": round(percentage, 2),
            "stage": "progress"
        }
        
        if details:
            log_data.update(details)
        
        self.logger.info("Task progress", **log_data)
    
    def log_completion(self, duration_seconds: float, results: Dict[str, Any] = None):
        """记录任务完成"""
        log_data = {
            "duration_seconds": round(duration_seconds, 2),
            "stage": "completion"
        }
        
        if results:
            log_data["results"] = results
        
        self.logger.info("Task completed", **log_data)
    
    def log_error(self, error: Exception, stage: str = "error", details: Dict[str, Any] = None):
        """记录任务错误"""
        log_data = {
            "error_type": type(error).__name__,
            "error_message": str(error),
            "stage": stage
        }
        
        if details:
            log_data.update(details)
        
        self.logger.error("Task failed", **log_data, exc_info=True)


class QueueLogger:
    """队列操作日志器"""
    
    def __init__(self):
        self.logger = get_task_logger("queue_manager")
    
    def log_task_added(self, task_type: str, queue_type: str, queue_size: int):
        """记录任务添加"""
        self.logger.info(
            "Task added to queue",
            task_type=task_type,
            queue_type=queue_type,
            queue_size=queue_size
        )
    
    def log_task_retrieved(self, task_type: str, queue_type: str, remaining: int):
        """记录任务获取"""
        self.logger.debug(
            "Task retrieved from queue",
            task_type=task_type,
            queue_type=queue_type,
            remaining_tasks=remaining
        )
    
    def log_queue_backfill(self, count: int):
        """记录队列回填"""
        self.logger.info(
            "Queue backfilled from database",
            backfilled_count=count
        )
    
    def log_queue_status(self, status: Dict[str, Any]):
        """记录队列状态"""
        self.logger.info("Queue status", **status)


class ProcessPoolLogger:
    """进程池日志器"""
    
    def __init__(self):
        self.logger = get_task_logger("process_pool")
    
    def log_pool_start(self, pool_size: int):
        """记录进程池启动"""
        self.logger.info("Process pool started", pool_size=pool_size)
    
    def log_pool_stop(self, pool_size: int):
        """记录进程池停止"""
        self.logger.info("Process pool stopped", pool_size=pool_size)
    
    def log_worker_start(self, worker_id: int):
        """记录工作进程启动"""
        self.logger.info("Worker started", worker_id=worker_id)
    
    def log_worker_stop(self, worker_id: int, processed_count: int, error_count: int):
        """记录工作进程停止"""
        self.logger.info(
            "Worker stopped",
            worker_id=worker_id,
            processed_count=processed_count,
            error_count=error_count
        )
    
    def log_worker_error(self, worker_id: int, error: Exception):
        """记录工作进程错误"""
        self.logger.error(
            "Worker error",
            worker_id=worker_id,
            error_type=type(error).__name__,
            error_message=str(error),
            exc_info=True
        )