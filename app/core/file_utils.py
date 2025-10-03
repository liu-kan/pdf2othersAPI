"""
文件操作工具
"""
import os
import shutil
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Union, Optional, List

import aiofiles
import aiofiles.os

from app.config import settings
from tools.b64_fname import encode_fname_safe


class FileManager:
    """文件管理器"""
    
    def __init__(self):
        self.storage_config = settings.storage
        self.cleanup_config = settings.cleanup
    
    def get_storage_path(
        self,
        blake3_hash: str,
        collision_id: int,
        file_type: str = "pdf",
        ensure_dir: bool = True
    ) -> Path:
        """
        获取文件存储路径
        根据设计文档使用 encode_fname_safe 计算路径层级
        """
        # 将blake3_hash转换为bytes
        blake3_bytes = bytes.fromhex(blake3_hash)
        
        # 使用encode_fname_safe计算路径层级
        hash_path_list = encode_fname_safe(blake3_bytes, trunc=8, strict=False, maxLevel=3)
        
        # 合成路径
        hash_path = os.path.join(*hash_path_list)
        storage_dir = self.storage_config.pdfs_path / hash_path
        if ensure_dir:
            storage_dir.mkdir(parents=True, exist_ok=True)
        
        file_extension = {
            "pdf": ".pdf",
            "md": ".md",
            "txt": ".txt"
        }.get(file_type, ".bin")
        
        return storage_dir / f"{collision_id}{file_extension}"
    
    def get_temp_dir(self, blake3_hash: str, collision_id: int) -> Path:
        """获取临时目录路径"""
        temp_dir = self.storage_config.tmp_trs_dir / blake3_hash / str(collision_id)
        temp_dir.mkdir(parents=True, exist_ok=True)
        return temp_dir
    
    def get_images_dir(
        self,
        blake3_hash: str,
        collision_id: int,
        ensure_dir: bool = True
    ) -> Path:
        """获取图片存储目录"""
        # 将blake3_hash转换为bytes
        blake3_bytes = bytes.fromhex(blake3_hash)
        
        # 使用encode_fname_safe计算路径层级
        hash_path_list = encode_fname_safe(blake3_bytes, trunc=8, strict=False, maxLevel=3)
        
        # 合成路径
        hash_path = os.path.join(*hash_path_list)
        images_dir = self.storage_config.pdfs_path / hash_path / "images"
        if ensure_dir:
            images_dir.mkdir(parents=True, exist_ok=True)
        return images_dir
    
    async def save_uploaded_file(self, file_content: bytes, blake3_hash: str, collision_id: int) -> Path:
        """保存上传的文件"""
        storage_path = self.get_storage_path(blake3_hash, collision_id, "pdf")
        
        async with aiofiles.open(storage_path, "wb") as f:
            await f.write(file_content)
        
        return storage_path
    
    def get_legacy_storage_path(
        self,
        blake3_hash: str,
        collision_id: int,
        file_type: str = "pdf",
        ensure_dir: bool = True
    ) -> Path:
        """
        获取旧版本的文件存储路径（向后兼容）
        """
        storage_dir = self.storage_config.pdfs_path / blake3_hash / str(collision_id)
        if ensure_dir:
            storage_dir.mkdir(parents=True, exist_ok=True)
        
        file_extension = {
            "pdf": ".pdf",
            "md": ".md",
            "txt": ".txt"
        }.get(file_type, ".bin")
        
        return storage_dir / f"{collision_id}{file_extension}"

    async def move_file(self, source: Union[str, Path], destination: Union[str, Path]) -> None:
        """异步移动文件"""
        source = Path(source)
        destination = Path(destination)
        
        # 确保目标目录存在
        destination.parent.mkdir(parents=True, exist_ok=True)
        
        # 使用异步文件操作
        await aiofiles.os.rename(str(source), str(destination))
    
    async def copy_file(self, source: Union[str, Path], destination: Union[str, Path]) -> None:
        """异步复制文件"""
        source = Path(source)
        destination = Path(destination)
        
        # 确保目标目录存在
        destination.parent.mkdir(parents=True, exist_ok=True)
        
        async with aiofiles.open(source, "rb") as src:
            async with aiofiles.open(destination, "wb") as dst:
                while chunk := await src.read(64 * 1024):  # 64KB chunks
                    await dst.write(chunk)
    
    def cleanup_temp_files(self, max_age_hours: Optional[int] = None) -> int:
        """清理临时文件"""
        if max_age_hours is None:
            max_age_hours = self.cleanup_config.temp_file_cleanup_hours
        
        cutoff_time = datetime.now() - timedelta(hours=max_age_hours)
        temp_dir = self.storage_config.tmp_trs_dir
        
        if not temp_dir.exists():
            return 0
        
        cleaned_count = 0
        
        for item in temp_dir.rglob("*"):
            if item.is_file():
                try:
                    file_mtime = datetime.fromtimestamp(item.stat().st_mtime)
                    if file_mtime < cutoff_time:
                        item.unlink()
                        cleaned_count += 1
                except (OSError, PermissionError):
                    # 忽略无法删除的文件
                    continue
        
        # 清理空目录
        for item in temp_dir.rglob("*"):
            if item.is_dir() and not any(item.iterdir()):
                try:
                    item.rmdir()
                except OSError:
                    # 忽略无法删除的目录
                    continue
        
        return cleaned_count
    
    def cleanup_old_files(self, max_age_days: Optional[int] = None) -> int:
        """清理旧文件"""
        if max_age_days is None:
            max_age_days = self.cleanup_config.old_file_cleanup_days
        
        cutoff_time = datetime.now() - timedelta(days=max_age_days)
        storage_dir = self.storage_config.pdfs_path
        
        if not storage_dir.exists():
            return 0
        
        cleaned_count = 0
        
        for item in storage_dir.rglob("*"):
            if item.is_file():
                try:
                    file_mtime = datetime.fromtimestamp(item.stat().st_mtime)
                    if file_mtime < cutoff_time:
                        item.unlink()
                        cleaned_count += 1
                except (OSError, PermissionError):
                    continue
        
        return cleaned_count
    
    def get_file_info(self, file_path: Union[str, Path]) -> dict:
        """获取文件信息"""
        file_path = Path(file_path)
        
        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
        
        stat = file_path.stat()
        
        return {
            "path": str(file_path),
            "name": file_path.name,
            "size": stat.st_size,
            "size_kb": (stat.st_size + 1023) // 1024,
            "created": datetime.fromtimestamp(stat.st_ctime),
            "modified": datetime.fromtimestamp(stat.st_mtime),
            "is_file": file_path.is_file(),
            "is_dir": file_path.is_dir(),
        }
    
    def list_files_in_directory(self, directory: Union[str, Path], pattern: str = "*") -> List[Path]:
        """列出目录中的文件"""
        directory = Path(directory)
        
        if not directory.exists():
            return []
        
        return list(directory.glob(pattern))
    
    async def ensure_directory_exists(self, directory: Union[str, Path]) -> Path:
        """确保目录存在"""
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        return directory


# 创建全局文件管理器实例
file_manager = FileManager()
