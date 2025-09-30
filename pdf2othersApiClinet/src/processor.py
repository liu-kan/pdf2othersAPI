"""
并发处理管理模块
"""

import time
from concurrent.futures import ThreadPoolExecutor, as_completed, Future
from pathlib import Path
from typing import List, Dict, Any, Callable, Optional
from dataclasses import dataclass

from config import ClientConfig
from api_client import PDF2othersClient, ConversionResult
from downloader import FileDownloader
from path_manager import PathManager
from progress import ProgressManager, SessionManager
from logger import ProgressLogger, FileLogger, APILogger
from exceptions import ProcessingError


@dataclass
class ProcessingTask:
    """处理任务"""
    pdf_path: Path
    source_base_dir: str
    task_id: str


@dataclass
class ProcessingResult:
    """处理结果"""
    pdf_path: Path
    success: bool
    conversion_result: Optional[ConversionResult] = None
    downloaded_files: Optional[Dict[str, List[Path]]] = None
    error: Optional[str] = None
    processing_time: float = 0.0


class ConcurrentProcessor:
    """并发处理管理器"""
    
    def __init__(self, config: ClientConfig, path_manager: PathManager,
                 progress_manager: ProgressManager, 
                 progress_logger: ProgressLogger = None,
                 file_logger: FileLogger = None,
                 api_logger: APILogger = None):
        self.config = config
        self.path_manager = path_manager
        self.progress_manager = progress_manager
        self.progress_logger = progress_logger
        self.file_logger = file_logger
        self.api_logger = api_logger
        
        # 创建线程池
        self.executor = ThreadPoolExecutor(max_workers=config.concurrency)
        
        # 创建组件实例
        self.api_client = PDF2othersClient(config, api_logger)
        self.downloader = FileDownloader(config, path_manager, file_logger)
    
    def process_pdfs_concurrently(self, pdf_files: List[Path], 
                                source_base_dirs: List[str]) -> List[ProcessingResult]:
        """
        并发处理PDF文件
        
        Args:
            pdf_files: PDF文件路径列表
            source_base_dirs: 源基础目录列表
            
        Returns:
            处理结果列表
        """
        if not pdf_files:
            return []
        
        # 创建会话管理器
        session_manager = SessionManager(self.progress_manager)
        session_manager.start_session(len(pdf_files))
        
        # 创建处理任务
        tasks = self._create_processing_tasks(pdf_files, source_base_dirs)
        
        # 获取待处理任务（考虑断点续传）
        pending_task_paths = set(self.progress_manager.get_pending_tasks())
        tasks_to_process = [task for task in tasks if str(task.pdf_path) in pending_task_paths]
        
        if self.progress_logger:
            self.progress_logger.info(f"开始并发处理 {len(tasks_to_process)} 个PDF文件",
                                    total_tasks=len(tasks_to_process),
                                    concurrency=self.config.concurrency)
        
        # 创建进度条
        progress_bar = self.progress_manager.create_progress_bar(
            len(tasks_to_process), "处理PDF文件"
        )
        
        # 提交任务到线程池
        future_to_task = {}
        for task in tasks_to_process:
            future = self.executor.submit(self._process_single_pdf, task)
            future_to_task[future] = task
        
        # 收集结果
        results = []
        
        try:
            for future in as_completed(future_to_task):
                task = future_to_task[future]
                
                try:
                    result = future.result()
                    results.append(result)
                    
                    # 更新会话进度
                    session_manager.update_session_progress(
                        str(task.pdf_path), result.success, result.error
                    )
                    
                    # 更新进度条
                    self.progress_manager.update_progress_bar(progress_bar)
                    
                except Exception as e:
                    # 处理线程异常
                    error_msg = f"处理线程异常: {e}"
                    result = ProcessingResult(
                        pdf_path=task.pdf_path,
                        success=False,
                        error=error_msg
                    )
                    results.append(result)
                    
                    # 标记任务失败
                    self.progress_manager.mark_task_failed(str(task.pdf_path), error_msg)
                    
                    # 更新会话进度
                    session_manager.update_session_progress(
                        str(task.pdf_path), False, error_msg
                    )
                    
                    # 更新进度条
                    self.progress_manager.update_progress_bar(progress_bar)
        
        finally:
            # 关闭进度条
            self.progress_manager.close_progress_bar(progress_bar)
        
        # 结束会话
        session_summary = session_manager.end_session()
        
        if self.progress_logger:
            self.progress_logger.info("并发处理完成",
                                    **session_summary)
        
        return results
    
    def _create_processing_tasks(self, pdf_files: List[Path], 
                               source_base_dirs: List[str]) -> List[ProcessingTask]:
        """创建处理任务列表"""
        tasks = []
        
        for pdf_file in pdf_files:
            # 找到对应的基础目录
            source_base_dir = self._find_base_directory(pdf_file, source_base_dirs)
            
            # 创建任务ID
            import uuid
            task_id = str(uuid.uuid4())
            
            task = ProcessingTask(
                pdf_path=pdf_file,
                source_base_dir=source_base_dir,
                task_id=task_id
            )
            tasks.append(task)
        
        return tasks
    
    def _find_base_directory(self, pdf_file: Path, source_base_dirs: List[str]) -> str:
        """找到PDF文件对应的基础目录"""
        pdf_resolved = pdf_file.resolve()
        
        for base_dir in source_base_dirs:
            try:
                base_resolved = Path(base_dir).resolve()
                pdf_resolved.relative_to(base_resolved)
                return base_dir
            except ValueError:
                continue
        
        # 如果找不到匹配的基础目录，使用文件的父目录
        return str(pdf_file.parent)
    
    def _process_single_pdf(self, task: ProcessingTask) -> ProcessingResult:
        """
        处理单个PDF文件
        
        Args:
            task: 处理任务
            
        Returns:
            处理结果
        """
        start_time = time.time()
        pdf_path_str = str(task.pdf_path)
        
        try:
            # 标记任务为处理中
            self.progress_manager.mark_task_processing(pdf_path_str)
            
            if self.file_logger:
                self.file_logger.conversion_start(pdf_path_str, self.config.types)
            
            if self.config.dry_run:
                # 试运行模式，模拟处理
                time.sleep(0.1)  # 模拟处理时间
                
                # 创建模拟结果
                conversion_result = ConversionResult(
                    task_id=task.task_id,
                    file_hash="simulation_hash",
                    collision_id=0,
                    processing_time=0.1
                )
                
                downloaded_files = {file_type: [] for file_type in self.config.types}
                
                # 标记任务完成
                self.progress_manager.mark_task_completed(
                    pdf_path_str, conversion_result.file_hash, 
                    conversion_result.collision_id, downloaded_files
                )
                
                processing_time = time.time() - start_time
                
                return ProcessingResult(
                    pdf_path=task.pdf_path,
                    success=True,
                    conversion_result=conversion_result,
                    downloaded_files=downloaded_files,
                    processing_time=processing_time
                )
            
            # 实际处理流程
            
            # 1. 上传并转换PDF
            conversion_result = self.api_client.upload_with_retry(
                task.pdf_path, "both", self.config.max_retries
            )
            
            if self.file_logger:
                self.file_logger.conversion_success(
                    pdf_path_str, conversion_result.file_hash, self.config.types
                )
            
            # 2. 下载转换结果
            downloaded_files = self.downloader.download_conversion_results(
                task.pdf_path, task.source_base_dir, conversion_result
            )
            
            # 3. 标记任务完成
            self.progress_manager.mark_task_completed(
                pdf_path_str, conversion_result.file_hash, 
                conversion_result.collision_id, downloaded_files
            )
            
            processing_time = time.time() - start_time
            
            return ProcessingResult(
                pdf_path=task.pdf_path,
                success=True,
                conversion_result=conversion_result,
                downloaded_files=downloaded_files,
                processing_time=processing_time
            )
        
        except Exception as e:
            # 处理失败
            error_msg = str(e)
            processing_time = time.time() - start_time
            
            if self.file_logger:
                self.file_logger.conversion_failed(pdf_path_str, error_msg)
            
            # 标记任务失败
            self.progress_manager.mark_task_failed(pdf_path_str, error_msg)
            
            return ProcessingResult(
                pdf_path=task.pdf_path,
                success=False,
                error=error_msg,
                processing_time=processing_time
            )
    
    def shutdown(self) -> None:
        """关闭并发处理器"""
        # 关闭线程池
        self.executor.shutdown(wait=True)
        
        # 关闭组件
        if hasattr(self.api_client, 'close'):
            self.api_client.close()
        
        if hasattr(self.downloader, 'close'):
            self.downloader.close()
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.shutdown()


class RetryManager:
    """重试管理器"""
    
    def __init__(self, max_retries: int = 3, base_delay: float = 1.0):
        self.max_retries = max_retries
        self.base_delay = base_delay
    
    def execute_with_retry(self, func: Callable, *args, **kwargs) -> Any:
        """
        执行函数并重试
        
        Args:
            func: 要执行的函数
            *args: 函数参数
            **kwargs: 函数关键字参数
            
        Returns:
            函数执行结果
            
        Raises:
            最后一次执行的异常
        """
        last_exception = None
        
        for attempt in range(self.max_retries + 1):
            try:
                return func(*args, **kwargs)
            
            except Exception as e:
                last_exception = e
                
                if attempt < self.max_retries:
                    delay = self._calculate_delay(attempt)
                    time.sleep(delay)
                    continue
                else:
                    break
        
        # 所有重试都失败
        raise last_exception
    
    def _calculate_delay(self, attempt: int) -> float:
        """计算重试延迟（指数退避）"""
        delay = self.base_delay * (2 ** attempt)
        max_delay = 60.0
        
        # 限制最大延迟
        delay = min(delay, max_delay)
        
        # 添加随机抖动
        import random
        jitter = random.uniform(0.1, 0.5)
        
        return delay + jitter


def create_concurrent_processor(config: ClientConfig, path_manager: PathManager,
                              progress_manager: ProgressManager,
                              progress_logger: ProgressLogger = None,
                              file_logger: FileLogger = None,
                              api_logger: APILogger = None) -> ConcurrentProcessor:
    """
    创建并发处理器实例
    
    Args:
        config: 客户端配置
        path_manager: 路径管理器
        progress_manager: 进度管理器
        progress_logger: 进度日志记录器
        file_logger: 文件日志记录器
        api_logger: API日志记录器
        
    Returns:
        并发处理器实例
    """
    return ConcurrentProcessor(
        config, path_manager, progress_manager,
        progress_logger, file_logger, api_logger
    )


def batch_process_with_limit(items: List[Any], batch_size: int, 
                           process_func: Callable) -> List[Any]:
    """
    批量处理数据，限制批次大小
    
    Args:
        items: 要处理的项目列表
        batch_size: 批次大小
        process_func: 处理函数
        
    Returns:
        处理结果列表
    """
    results = []
    
    for i in range(0, len(items), batch_size):
        batch = items[i:i + batch_size]
        batch_results = process_func(batch)
        results.extend(batch_results)
    
    return results