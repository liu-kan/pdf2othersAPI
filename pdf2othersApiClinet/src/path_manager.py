"""
输出路径管理模块
"""

import os
import re
from pathlib import Path
from typing import Optional, List
from config import ClientConfig
from exceptions import FileSystemError, ValidationError


class PathManager:
    """路径管理器"""
    
    def __init__(self, config: ClientConfig):
        self.config = config
        self.base_output_path = Path(config.output_path)
        self.mode = config.get_output_mode()
        
        # 确保输出目录存在
        if not config.dry_run:
            self.ensure_directory_exists(self.base_output_path)
    
    def get_output_path(self, source_pdf_path: Path, source_base_dir: str, 
                       file_hash: str, collision_id: int, file_type: str, 
                       image_filename: str = None) -> Path:
        """
        获取输出文件路径
        
        Args:
            source_pdf_path: 源PDF文件路径
            source_base_dir: 源PDF基础目录
            file_hash: 文件哈希值
            collision_id: 冲突ID
            file_type: 文件类型 (md, txt, jpg, pdf)
            image_filename: 图片文件名（仅用于图片）
            
        Returns:
            输出文件路径
        """
        if self.mode == "flat":
            return self._get_flat_path(file_hash, collision_id, file_type, image_filename)
        else:
            return self._get_structured_path(source_pdf_path, source_base_dir, 
                                           file_hash, collision_id, file_type, image_filename)
    
    def _get_flat_path(self, file_hash: str, collision_id: int, 
                      file_type: str, image_filename: str = None) -> Path:
        """获取平铺模式的输出路径"""
        filename = self.generate_filename(file_hash, collision_id, file_type, image_filename)
        return self.base_output_path / filename
    
    def _get_structured_path(self, source_pdf_path: Path, source_base_dir: str,
                           file_hash: str, collision_id: int, file_type: str, 
                           image_filename: str = None) -> Path:
        """获取结构化模式的输出路径"""
        # 计算相对于源目录的路径
        try:
            source_base = Path(source_base_dir).resolve()
            source_full = source_pdf_path.resolve()
            relative_path = source_full.relative_to(source_base)
        except ValueError:
            # 如果文件不在源目录下，使用文件名
            relative_path = source_pdf_path.name
        
        # 构建输出目录结构
        output_dir = self.base_output_path / relative_path.parent
        
        # 生成文件名
        filename = self.generate_filename(file_hash, collision_id, file_type, image_filename)
        
        return output_dir / filename
    
    def generate_filename(self, file_hash: str, collision_id: int, 
                         file_type: str, image_filename: str = None) -> str:
        """
        生成输出文件名
        
        Args:
            file_hash: 文件哈希值
            collision_id: 冲突ID
            file_type: 文件类型
            image_filename: 图片原始文件名
            
        Returns:
            生成的文件名
        """
        if file_type == "jpg" and image_filename:
            # 图片文件格式: {file_hash}-{image_filename}.jpg
            return f"{file_hash}-{image_filename}"
        else:
            # 文档文件格式: {file_hash}-{collision_id}.{ext}
            return f"{file_hash}-{collision_id}.{file_type}"
    
    def ensure_directory_exists(self, path: Path) -> None:
        """确保目录存在"""
        try:
            path.mkdir(parents=True, exist_ok=True)
        except PermissionError:
            raise FileSystemError(f"没有权限创建目录: {path}")
        except OSError as e:
            raise FileSystemError(f"创建目录失败: {path}, 错误: {e}")
    
    def resolve_conflicts(self, target_path: Path) -> Path:
        """
        解决文件名冲突
        
        Args:
            target_path: 目标文件路径
            
        Returns:
            解决冲突后的文件路径
        """
        if not target_path.exists():
            return target_path
        
        # 如果文件已存在，添加序号后缀
        base_name = target_path.stem
        extension = target_path.suffix
        parent_dir = target_path.parent
        
        counter = 1
        while True:
            new_name = f"{base_name}_{counter}{extension}"
            new_path = parent_dir / new_name
            if not new_path.exists():
                return new_path
            counter += 1
            
            # 防止无限循环
            if counter > 1000:
                raise FileSystemError(f"无法解决文件名冲突: {target_path}")
    
    def sanitize_filename(self, filename: str) -> str:
        """
        清理文件名，移除非法字符
        
        Args:
            filename: 原始文件名
            
        Returns:
            清理后的文件名
        """
        # 移除或替换非法字符
        illegal_chars = r'[<>:"/\\|?*]'
        sanitized = re.sub(illegal_chars, '_', filename)
        
        # 移除控制字符
        sanitized = re.sub(r'[\x00-\x1f\x7f-\x9f]', '', sanitized)
        
        # 移除前后空格和点
        sanitized = sanitized.strip(' .')
        
        # 确保文件名不为空
        if not sanitized:
            sanitized = "unnamed"
        
        # 限制文件名长度
        max_length = 200
        if len(sanitized) > max_length:
            name_part = sanitized[:max_length - 20]
            extension_part = sanitized[-20:] if '.' in sanitized[-20:] else ''
            sanitized = name_part + extension_part
        
        return sanitized
    
    def get_relative_path_from_base(self, file_path: Path, base_path: Path) -> str:
        """
        获取相对于基础路径的相对路径
        
        Args:
            file_path: 文件路径
            base_path: 基础路径
            
        Returns:
            相对路径字符串
        """
        try:
            return str(file_path.relative_to(base_path))
        except ValueError:
            return str(file_path)
    
    def validate_output_path(self, output_path: Path) -> None:
        """
        验证输出路径
        
        Args:
            output_path: 输出路径
            
        Raises:
            ValidationError: 当路径无效时
        """
        parent_dir = output_path.parent
        
        # 检查父目录是否存在或可以创建
        if not parent_dir.exists():
            try:
                parent_dir.mkdir(parents=True, exist_ok=True)
            except PermissionError:
                raise ValidationError(f"没有权限创建目录: {parent_dir}")
            except OSError as e:
                raise ValidationError(f"无法创建目录: {parent_dir}, 错误: {e}")
        
        # 检查是否有写入权限
        if not os.access(parent_dir, os.W_OK):
            raise ValidationError(f"没有写入权限: {parent_dir}")
        
        # 检查磁盘空间（简单检查）
        try:
            stat = os.statvfs(parent_dir)
            free_space = stat.f_bavail * stat.f_frsize
            if free_space < 1024 * 1024:  # 至少1MB空间
                raise ValidationError(f"磁盘空间不足: {parent_dir}")
        except (OSError, AttributeError):
            # 某些系统可能不支持statvfs
            pass
    
    def list_output_files(self, file_hash: str, collision_id: int) -> List[Path]:
        """
        列出指定文件哈希的所有输出文件
        
        Args:
            file_hash: 文件哈希值
            collision_id: 冲突ID
            
        Returns:
            输出文件路径列表
        """
        output_files = []
        
        # 根据模式搜索文件
        if self.mode == "flat":
            # 平铺模式：在基础目录中搜索
            pattern = f"{file_hash}-{collision_id}.*"
            for file_path in self.base_output_path.glob(pattern):
                if file_path.is_file():
                    output_files.append(file_path)
            
            # 搜索图片文件
            image_pattern = f"{file_hash}-*.jpg"
            for file_path in self.base_output_path.glob(image_pattern):
                if file_path.is_file():
                    output_files.append(file_path)
        else:
            # 结构化模式：递归搜索
            pattern = f"{file_hash}-{collision_id}.*"
            for file_path in self.base_output_path.rglob(pattern):
                if file_path.is_file():
                    output_files.append(file_path)
            
            # 搜索图片文件
            image_pattern = f"{file_hash}-*.jpg"
            for file_path in self.base_output_path.rglob(image_pattern):
                if file_path.is_file():
                    output_files.append(file_path)
        
        return sorted(output_files)
    
    def cleanup_temp_files(self, pattern: str = "*.tmp") -> int:
        """
        清理临时文件
        
        Args:
            pattern: 文件模式
            
        Returns:
            清理的文件数量
        """
        cleaned_count = 0
        
        try:
            for temp_file in self.base_output_path.rglob(pattern):
                if temp_file.is_file():
                    try:
                        temp_file.unlink()
                        cleaned_count += 1
                    except (OSError, PermissionError):
                        # 忽略无法删除的文件
                        pass
        except Exception:
            # 忽略搜索错误
            pass
        
        return cleaned_count
    
    def get_disk_usage(self) -> dict:
        """
        获取输出目录的磁盘使用情况
        
        Returns:
            磁盘使用情况字典
        """
        try:
            stat = os.statvfs(self.base_output_path)
            total_space = stat.f_blocks * stat.f_frsize
            free_space = stat.f_bavail * stat.f_frsize
            used_space = total_space - free_space
            
            return {
                "total": total_space,
                "used": used_space,
                "free": free_space,
                "usage_percent": (used_space / total_space * 100) if total_space > 0 else 0
            }
        except (OSError, AttributeError):
            return {
                "total": 0,
                "used": 0,
                "free": 0,
                "usage_percent": 0
            }
    
    def create_directory_structure(self, pdf_files: List[Path], base_dirs: List[str]) -> None:
        """
        预创建目录结构（用于结构化模式）
        
        Args:
            pdf_files: PDF文件列表
            base_dirs: 基础目录列表
        """
        if self.mode == "flat" or self.config.dry_run:
            return
        
        created_dirs = set()
        
        for pdf_file in pdf_files:
            # 找到对应的基础目录
            source_base_dir = None
            for base_dir in base_dirs:
                try:
                    pdf_file.resolve().relative_to(Path(base_dir).resolve())
                    source_base_dir = base_dir
                    break
                except ValueError:
                    continue
            
            if source_base_dir:
                # 计算输出目录
                try:
                    source_base = Path(source_base_dir).resolve()
                    source_full = pdf_file.resolve()
                    relative_path = source_full.relative_to(source_base)
                    output_dir = self.base_output_path / relative_path.parent
                    
                    if output_dir not in created_dirs:
                        self.ensure_directory_exists(output_dir)
                        created_dirs.add(output_dir)
                except (ValueError, FileSystemError):
                    # 忽略无法处理的路径
                    pass


def create_path_manager(config: ClientConfig) -> PathManager:
    """
    创建路径管理器实例
    
    Args:
        config: 客户端配置
        
    Returns:
        路径管理器实例
    """
    return PathManager(config)


def format_file_size(size_bytes: int) -> str:
    """
    格式化文件大小为人类可读的形式
    
    Args:
        size_bytes: 文件大小（字节）
        
    Returns:
        格式化的文件大小字符串
    """
    if size_bytes == 0:
        return "0 B"
    
    size_names = ["B", "KB", "MB", "GB", "TB"]
    import math
    i = int(math.floor(math.log(size_bytes, 1024)))
    p = math.pow(1024, i)
    s = round(size_bytes / p, 2)
    
    return f"{s} {size_names[i]}"