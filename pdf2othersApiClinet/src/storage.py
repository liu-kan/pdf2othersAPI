"""
状态存储模块
"""

import json
import shutil
from pathlib import Path
from typing import Dict, Any, Optional
from datetime import datetime, UTC
from exceptions import FileSystemError, StateError


def _utc_now_iso() -> str:
    """返回UTC时间的ISO格式字符串并以Z结尾"""
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


class StateStorage:
    """状态存储管理器"""
    
    def __init__(self, state_file: str = ".pdf2others_state.json"):
        self.state_file = Path(state_file)
        self.backup_dir = Path(".pdf2others_backups")
    
    def save_json(self, data: Dict[str, Any]) -> None:
        """保存JSON数据到状态文件"""
        try:
            # 备份现有状态文件
            if self.state_file.exists():
                self._backup_state()
            
            # 添加保存时间戳
            data["last_saved"] = _utc_now_iso()
            
            # 保存新状态
            with open(self.state_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                
        except Exception as e:
            raise FileSystemError(f"保存状态文件失败: {e}")
    
    def load_json(self) -> Optional[Dict[str, Any]]:
        """从状态文件加载JSON数据"""
        if not self.state_file.exists():
            return None
        
        try:
            with open(self.state_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return data
        except Exception as e:
            # 尝试从备份恢复
            backup_file = self._get_latest_backup()
            if backup_file:
                try:
                    with open(backup_file, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        # 记录从备份恢复
                        print(f"⚠️  从备份文件恢复状态: {backup_file}")
                        return data
                except Exception:
                    pass
            
            raise StateError(f"加载状态文件失败: {e}")
    
    def _backup_state(self) -> None:
        """备份状态文件"""
        if not self.state_file.exists():
            return
        
        # 创建备份目录
        self.backup_dir.mkdir(exist_ok=True)
        
        # 生成备份文件名
        timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        backup_file = self.backup_dir / f"state_{timestamp}.json"
        
        # 复制文件
        shutil.copy2(self.state_file, backup_file)
    
    def _get_latest_backup(self) -> Optional[Path]:
        """获取最新的备份文件"""
        if not self.backup_dir.exists():
            return None
        
        backup_files = list(self.backup_dir.glob("state_*.json"))
        if not backup_files:
            return None
        
        return max(backup_files, key=lambda p: p.stat().st_mtime)
    
    def cleanup_old_backups(self, keep_days: int = 7) -> None:
        """清理旧的备份文件"""
        if not self.backup_dir.exists():
            return
        
        cutoff_time = datetime.now(UTC).timestamp() - (keep_days * 24 * 3600)
        
        for backup_file in self.backup_dir.glob("state_*.json"):
            if backup_file.stat().st_mtime < cutoff_time:
                backup_file.unlink()
    
    def delete_state(self) -> None:
        """删除状态文件"""
        if self.state_file.exists():
            self.state_file.unlink()
    
    def get_state_file_path(self) -> Path:
        """获取状态文件路径"""
        return self.state_file


class TaskState:
    """任务状态管理"""
    
    # 任务状态常量
    STATUS_PENDING = "pending"
    STATUS_PROCESSING = "processing"
    STATUS_COMPLETED = "completed"
    STATUS_FAILED = "failed"
    
    # 下载状态常量
    DOWNLOAD_PENDING = "pending"
    DOWNLOAD_COMPLETED = "completed"
    DOWNLOAD_FAILED = "failed"
    
    def __init__(self, storage: StateStorage):
        self.storage = storage
        self._state_data = None
    
    def initialize_state(self, config: dict) -> None:
        """初始化状态数据"""
        import uuid
        
        self._state_data = {
            "session_id": str(uuid.uuid4()),
            "start_time": _utc_now_iso(),
            "config": config,
            "tasks": {},
            "statistics": {
                "total_files": 0,
                "completed": 0,
                "failed": 0,
                "pending": 0,
                "processing": 0
            }
        }
    
    def load_state(self) -> bool:
        """加载现有状态"""
        self._state_data = self.storage.load_json()
        return self._state_data is not None
    
    def save_state(self) -> None:
        """保存当前状态"""
        if self._state_data is None:
            raise StateError("状态数据未初始化")
        
        # 更新统计信息
        self._update_statistics()
        
        # 保存到文件
        self.storage.save_json(self._state_data)
    
    def add_task(self, pdf_path: str) -> None:
        """添加新任务"""
        if self._state_data is None:
            raise StateError("状态数据未初始化")
        
        if pdf_path not in self._state_data["tasks"]:
            self._state_data["tasks"][pdf_path] = {
                "status": self.STATUS_PENDING,
                "file_hash": None,
                "collision_id": None,
                "converted_at": None,
                "downloads": {},
                "error": None,
                "retry_count": 0
            }
            self._state_data["statistics"]["total_files"] += 1
    
    def update_task_status(self, pdf_path: str, status: str, **kwargs) -> None:
        """更新任务状态"""
        if self._state_data is None or pdf_path not in self._state_data["tasks"]:
            raise StateError(f"任务不存在: {pdf_path}")
        
        task = self._state_data["tasks"][pdf_path]
        task["status"] = status
        
        # 更新其他字段
        for key, value in kwargs.items():
            task[key] = value
        
        # 特殊处理
        if status == self.STATUS_COMPLETED:
            task["converted_at"] = _utc_now_iso()
        elif status == self.STATUS_FAILED:
            task["retry_count"] = task.get("retry_count", 0) + 1
    
    def update_download_status(self, pdf_path: str, file_type: str, status: str, **kwargs) -> None:
        """更新下载状态"""
        if self._state_data is None or pdf_path not in self._state_data["tasks"]:
            raise StateError(f"任务不存在: {pdf_path}")
        
        task = self._state_data["tasks"][pdf_path]
        if "downloads" not in task:
            task["downloads"] = {}
        
        if file_type not in task["downloads"]:
            task["downloads"][file_type] = {}
        
        task["downloads"][file_type]["status"] = status
        
        # 更新其他字段
        for key, value in kwargs.items():
            task["downloads"][file_type][key] = value
    
    def add_image_download(self, pdf_path: str, filename: str, status: str, **kwargs) -> None:
        """添加图片下载状态"""
        if self._state_data is None or pdf_path not in self._state_data["tasks"]:
            raise StateError(f"任务不存在: {pdf_path}")
        
        task = self._state_data["tasks"][pdf_path]
        if "downloads" not in task:
            task["downloads"] = {}
        
        if "images" not in task["downloads"]:
            task["downloads"]["images"] = []
        
        image_download = {
            "filename": filename,
            "status": status
        }
        image_download.update(kwargs)
        
        # 查找是否已存在
        for i, img in enumerate(task["downloads"]["images"]):
            if img["filename"] == filename:
                task["downloads"]["images"][i] = image_download
                return
        
        # 添加新的图片下载记录
        task["downloads"]["images"].append(image_download)
    
    def get_pending_tasks(self) -> list:
        """获取待处理任务"""
        if self._state_data is None:
            return []
        
        pending_tasks = []
        for pdf_path, task in self._state_data["tasks"].items():
            if task["status"] in [self.STATUS_PENDING, self.STATUS_FAILED]:
                pending_tasks.append(pdf_path)
        
        return pending_tasks
    
    def get_task_status(self, pdf_path: str) -> Optional[str]:
        """获取任务状态"""
        if self._state_data is None or pdf_path not in self._state_data["tasks"]:
            return None
        
        return self._state_data["tasks"][pdf_path]["status"]
    
    def get_statistics(self) -> dict:
        """获取统计信息"""
        if self._state_data is None:
            return {}
        
        self._update_statistics()
        return self._state_data["statistics"].copy()
    
    def _update_statistics(self) -> None:
        """更新统计信息"""
        if self._state_data is None:
            return
        
        stats = {
            "total_files": len(self._state_data["tasks"]),
            "completed": 0,
            "failed": 0,
            "pending": 0,
            "processing": 0
        }
        
        for task in self._state_data["tasks"].values():
            status = task["status"]
            if status == self.STATUS_COMPLETED:
                stats["completed"] += 1
            elif status == self.STATUS_FAILED:
                stats["failed"] += 1
            elif status == self.STATUS_PENDING:
                stats["pending"] += 1
            elif status == self.STATUS_PROCESSING:
                stats["processing"] += 1
        
        self._state_data["statistics"] = stats
    
    def is_task_completed(self, pdf_path: str) -> bool:
        """检查任务是否已完成"""
        return self.get_task_status(pdf_path) == self.STATUS_COMPLETED
    
    def should_retry_task(self, pdf_path: str, max_retries: int = 3) -> bool:
        """检查任务是否应该重试"""
        if self._state_data is None or pdf_path not in self._state_data["tasks"]:
            return False
        
        task = self._state_data["tasks"][pdf_path]
        return (task["status"] == self.STATUS_FAILED and 
                task.get("retry_count", 0) < max_retries)
