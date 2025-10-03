"""
进度管理和断点续传模块
"""

import time
from datetime import datetime, UTC
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, asdict

from config import ClientConfig
from storage import StateStorage, TaskState
from logger import ProgressLogger
from exceptions import StateError


def _utc_now() -> datetime:
    """返回带UTC时区的当前时间"""
    return datetime.now(UTC)


def _isoformat_z(dt: datetime) -> str:
    """将UTC时间格式化为以Z结尾的ISO字符串"""
    return dt.isoformat().replace("+00:00", "Z")


@dataclass
class TaskProgress:
    """任务进度信息"""
    pdf_path: str
    status: str
    file_hash: Optional[str] = None
    collision_id: Optional[int] = None
    converted_at: Optional[str] = None
    downloads: Dict[str, Any] = None
    error: Optional[str] = None
    retry_count: int = 0
    
    def __post_init__(self):
        if self.downloads is None:
            self.downloads = {}


class ProgressManager:
    """进度管理器"""
    
    def __init__(self, config: ClientConfig, progress_logger: ProgressLogger = None):
        self.config = config
        self.progress_logger = progress_logger
        self.storage = StateStorage(config.state_file)
        self.task_state = TaskState(self.storage)
        self.session_start_time = _utc_now()
        
        # 初始化或加载状态
        self._initialize_state()
    
    def _initialize_state(self) -> None:
        """初始化状态管理"""
        if self.config.resume and not self.config.force:
            # 尝试加载现有状态
            if self.task_state.load_state():
                if self.progress_logger:
                    stats = self.task_state.get_statistics()
                    pending = stats.get("pending", 0) + stats.get("failed", 0)
                    total = stats.get("total_files", 0)
                    self.progress_logger.info(f"从断点继续处理，待处理任务: {pending}/{total}")
                return
        
        # 创建新的状态
        config_dict = {
            "api_url": self.config.api_url,
            "output_path": self.config.output_path,
            "types": self.config.types,
            "mode": self.config.get_output_mode(),
            "concurrency": self.config.concurrency
        }
        self.task_state.initialize_state(config_dict)
    
    def add_pdf_files(self, pdf_files: List[Path]) -> None:
        """添加PDF文件到任务列表"""
        for pdf_file in pdf_files:
            pdf_path_str = str(pdf_file)
            
            # 如果是强制模式，重置已存在的任务
            if self.config.force:
                self.task_state.update_task_status(pdf_path_str, TaskState.STATUS_PENDING)
            else:
                # 只添加新任务或失败的任务
                if not self.task_state.is_task_completed(pdf_path_str):
                    self.task_state.add_task(pdf_path_str)
        
        # 保存状态
        self.save_state()
    
    def get_pending_tasks(self) -> List[str]:
        """获取待处理任务列表"""
        pending_tasks = self.task_state.get_pending_tasks()
        
        # 如果不是强制模式，过滤掉重试次数过多的任务
        if not self.config.force:
            filtered_tasks = []
            for task_path in pending_tasks:
                if self.task_state.should_retry_task(task_path, self.config.max_retries):
                    filtered_tasks.append(task_path)
                elif self.task_state.get_task_status(task_path) == TaskState.STATUS_PENDING:
                    filtered_tasks.append(task_path)
            return filtered_tasks
        
        return pending_tasks
    
    def mark_task_processing(self, pdf_path: str) -> None:
        """标记任务为处理中"""
        self.task_state.update_task_status(
            pdf_path, 
            TaskState.STATUS_PROCESSING,
            processing_started_at=_isoformat_z(_utc_now())
        )
    
    def mark_task_completed(self, pdf_path: str, file_hash: str, collision_id: int, 
                          downloaded_files: Dict[str, List[Path]]) -> None:
        """标记任务为已完成"""
        # 构建下载记录
        downloads = {}
        
        for file_type, file_paths in downloaded_files.items():
            if file_type in ["md", "txt", "pdf"] and file_paths:
                downloads[file_type] = {
                    "status": TaskState.DOWNLOAD_COMPLETED,
                    "path": str(file_paths[0])
                }
            elif file_type == "jpg" and file_paths:
                downloads["images"] = []
                for file_path in file_paths:
                    downloads["images"].append({
                        "status": TaskState.DOWNLOAD_COMPLETED,
                        "filename": file_path.name,
                        "path": str(file_path)
                    })
        
        self.task_state.update_task_status(
            pdf_path,
            TaskState.STATUS_COMPLETED,
            file_hash=file_hash,
            collision_id=collision_id,
            downloads=downloads,
            error=None
        )
        
        # 保存状态
        self.save_state()
    
    def mark_task_failed(self, pdf_path: str, error: str) -> None:
        """标记任务为失败"""
        self.task_state.update_task_status(
            pdf_path,
            TaskState.STATUS_FAILED,
            error=error,
            failed_at=_isoformat_z(_utc_now())
        )
        
        # 保存状态
        self.save_state()
    
    def save_state(self) -> None:
        """保存当前状态"""
        try:
            self.task_state.save_state()
            if self.progress_logger:
                stats = self.task_state.get_statistics()
                self.progress_logger.debug(f"状态已保存", **stats)
        except Exception as e:
            if self.progress_logger:
                self.progress_logger.error(f"保存状态失败: {e}")
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        stats = self.task_state.get_statistics()
        
        # 添加时间信息
        current_time = _utc_now()
        elapsed_time = (current_time - self.session_start_time).total_seconds()

        stats.update({
            "elapsed_time": elapsed_time,
            "start_time": _isoformat_z(self.session_start_time),
            "current_time": _isoformat_z(current_time)
        })
        
        # 计算速度信息
        if elapsed_time > 0 and stats["completed"] > 0:
            stats["processing_speed"] = stats["completed"] / elapsed_time  # 文件/秒
            
            # 估算剩余时间
            if stats["pending"] > 0:
                eta_seconds = stats["pending"] / stats["processing_speed"]
                stats["eta_seconds"] = eta_seconds
                stats["eta_formatted"] = self._format_time(eta_seconds)
        
        return stats
    
    def display_progress(self, force_update: bool = False) -> None:
        """显示进度信息"""
        if self.config.quiet and not force_update:
            return
        
        stats = self.get_statistics()
        
        total = stats["total_files"]
        completed = stats["completed"]
        failed = stats["failed"]
        processing = stats["processing"]
        pending = stats["pending"]
        
        if total == 0:
            return
        
        progress_percent = (completed / total) * 100 if total > 0 else 0
        
        # 构建进度信息
        progress_info = f"进度: {completed}/{total} ({progress_percent:.1f}%)"
        
        if failed > 0:
            progress_info += f", 失败: {failed}"
        
        if processing > 0:
            progress_info += f", 处理中: {processing}"
        
        if pending > 0:
            progress_info += f", 待处理: {pending}"
        
        # 添加速度和ETA信息
        if "processing_speed" in stats:
            speed = stats["processing_speed"]
            progress_info += f", 速度: {speed:.2f} 文件/秒"
        
        if "eta_formatted" in stats:
            progress_info += f", 预计剩余: {stats['eta_formatted']}"
        
        if self.progress_logger:
            self.progress_logger.info(progress_info)
    
    def display_final_summary(self) -> None:
        """显示最终摘要"""
        stats = self.get_statistics()
        
        total = stats["total_files"]
        completed = stats["completed"]
        failed = stats["failed"]
        elapsed_time = stats["elapsed_time"]
        
        print("\n" + "="*60)
        print("📊 处理完成摘要")
        print("="*60)
        print(f"总文件数: {total}")
        print(f"成功处理: {completed}")
        print(f"处理失败: {failed}")
        print(f"成功率: {(completed/total*100):.1f}%" if total > 0 else "N/A")
        print(f"总耗时: {self._format_time(elapsed_time)}")
        
        if completed > 0 and elapsed_time > 0:
            avg_speed = completed / elapsed_time
            print(f"平均速度: {avg_speed:.2f} 文件/秒")
        
        print(f"输出目录: {self.config.output_path}")
        print(f"输出模式: {self.config.get_output_mode()}")
        print(f"文件类型: {', '.join(self.config.types)}")
        print("="*60)
        
        # 显示失败的文件（如果有）
        if failed > 0:
            print(f"\n❌ 失败的文件 ({failed} 个):")
            failed_files = self._get_failed_files()
            for i, (file_path, error) in enumerate(failed_files[:10], 1):  # 最多显示10个
                print(f"  {i}. {file_path}")
                print(f"     错误: {error}")
            
            if len(failed_files) > 10:
                print(f"     ... 还有 {len(failed_files) - 10} 个失败文件")
            
            print(f"\n💡 提示: 可以使用 --resume 参数重新运行失败的任务")
    
    def _get_failed_files(self) -> List[tuple]:
        """获取失败文件列表"""
        failed_files = []
        
        if self.task_state._state_data:
            for pdf_path, task_data in self.task_state._state_data["tasks"].items():
                if task_data["status"] == TaskState.STATUS_FAILED:
                    error = task_data.get("error", "未知错误")
                    failed_files.append((pdf_path, error))
        
        return failed_files
    
    def _format_time(self, seconds: float) -> str:
        """格式化时间为人类可读形式"""
        if seconds < 60:
            return f"{seconds:.1f}秒"
        elif seconds < 3600:
            minutes = seconds / 60
            return f"{minutes:.1f}分钟"
        else:
            hours = seconds / 3600
            return f"{hours:.1f}小时"
    
    def cleanup_state(self) -> None:
        """清理状态文件"""
        if self.config.force:
            self.storage.delete_state()
        else:
            # 清理旧备份
            self.storage.cleanup_old_backups()
    
    def get_resume_info(self) -> Optional[Dict[str, Any]]:
        """获取断点续传信息"""
        if not self.task_state._state_data:
            return None
        
        stats = self.get_statistics()
        
        return {
            "has_previous_session": True,
            "session_id": self.task_state._state_data.get("session_id"),
            "previous_start_time": self.task_state._state_data.get("start_time"),
            "total_files": stats["total_files"],
            "completed": stats["completed"],
            "failed": stats["failed"],
            "pending": stats["pending"]
        }
    
    def validate_resume_compatibility(self, current_config: Dict[str, Any]) -> bool:
        """验证断点续传兼容性"""
        if not self.task_state._state_data:
            return True
        
        stored_config = self.task_state._state_data.get("config", {})
        
        # 检查关键配置是否匹配
        critical_keys = ["api_url", "output_path", "types", "mode"]
        
        for key in critical_keys:
            if stored_config.get(key) != current_config.get(key):
                if self.progress_logger:
                    self.progress_logger.warning(f"配置不匹配: {key}, 存储值: {stored_config.get(key)}, "
                                               f"当前值: {current_config.get(key)}")
                return False
        
        return True
    
    def create_progress_bar(self, total: int, desc: str = "处理中"):
        """创建进度条"""
        if self.config.quiet:
            return None
        
        try:
            from tqdm import tqdm
            return tqdm(total=total, desc=desc, unit="文件")
        except ImportError:
            return None
    
    def update_progress_bar(self, progress_bar, advance: int = 1):
        """更新进度条"""
        if progress_bar:
            progress_bar.update(advance)
    
    def close_progress_bar(self, progress_bar):
        """关闭进度条"""
        if progress_bar:
            progress_bar.close()


class SessionManager:
    """会话管理器"""
    
    def __init__(self, progress_manager: ProgressManager):
        self.progress_manager = progress_manager
        self.start_time = time.time()
        self.processed_files = 0
        self.failed_files = 0
    
    def start_session(self, total_files: int) -> None:
        """开始处理会话"""
        self.total_files = total_files
        self.start_time = time.time()
        
        if self.progress_manager.progress_logger:
            self.progress_manager.progress_logger.info(
                f"开始处理 {total_files} 个PDF文件",
                total_files=total_files,
                concurrency=self.progress_manager.config.concurrency,
                output_mode=self.progress_manager.config.get_output_mode()
            )
    
    def update_session_progress(self, pdf_path: str, success: bool, error: str = None) -> None:
        """更新会话进度"""
        if success:
            self.processed_files += 1
        else:
            self.failed_files += 1
        
        # 每处理10个文件或出现错误时显示进度
        if (self.processed_files + self.failed_files) % 10 == 0 or not success:
            self.progress_manager.display_progress()
    
    def end_session(self) -> Dict[str, Any]:
        """结束处理会话"""
        end_time = time.time()
        session_duration = end_time - self.start_time
        
        session_summary = {
            "total_files": getattr(self, 'total_files', 0),
            "processed_files": self.processed_files,
            "failed_files": self.failed_files,
            "success_rate": (self.processed_files / getattr(self, 'total_files', 1)) * 100,
            "session_duration": session_duration,
            "average_speed": self.processed_files / session_duration if session_duration > 0 else 0
        }
        
        return session_summary


def create_progress_manager(config: ClientConfig, 
                          progress_logger: ProgressLogger = None) -> ProgressManager:
    """
    创建进度管理器实例
    
    Args:
        config: 客户端配置
        progress_logger: 进度日志记录器
        
    Returns:
        进度管理器实例
    """
    return ProgressManager(config, progress_logger)


def format_progress_info(current: int, total: int, elapsed_time: float = None) -> str:
    """
    格式化进度信息
    
    Args:
        current: 当前进度
        total: 总数
        elapsed_time: 已用时间
        
    Returns:
        格式化的进度字符串
    """
    if total == 0:
        return "进度: 0/0 (0%)"
    
    percentage = (current / total) * 100
    progress_str = f"进度: {current}/{total} ({percentage:.1f}%)"
    
    if elapsed_time and elapsed_time > 0:
        speed = current / elapsed_time
        progress_str += f", 速度: {speed:.2f} 文件/秒"
        
        if current < total:
            remaining = total - current
            eta = remaining / speed
            progress_str += f", 预计剩余: {_format_duration(eta)}"
    
    return progress_str


def _format_duration(seconds: float) -> str:
    """格式化时间长度"""
    if seconds < 60:
        return f"{seconds:.1f}秒"
    elif seconds < 3600:
        minutes = seconds / 60
        return f"{minutes:.1f}分钟"
    else:
        hours = seconds / 3600
        return f"{hours:.1f}小时"
