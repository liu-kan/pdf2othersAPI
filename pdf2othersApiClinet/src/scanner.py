"""
PDF文件扫描和发现模块
"""

import mimetypes
from pathlib import Path
from typing import List, Generator, Tuple, Optional
from exceptions import FileSystemError, ValidationError
from logger import FileLogger


class PDFScanner:
    """PDF文件扫描器"""
    
    # 支持的PDF文件扩展名
    PDF_EXTENSIONS = {'.pdf'}
    
    # PDF文件的MIME类型
    PDF_MIME_TYPES = {'application/pdf'}
    
    def __init__(self, file_logger: FileLogger = None):
        self.file_logger = file_logger
        # 初始化mimetypes
        mimetypes.init()
    
    def scan_directories(
        self,
        directories: List[str],
        recursive: bool = False,
        order: str = "old2new",
        max_files: Optional[int] = None
    ) -> List[Path]:
        """
        扫描指定目录，发现所有PDF文件
        
        Args:
            directories: 要扫描的目录列表
            recursive: 是否递归扫描子目录
            
        Returns:
            发现的PDF文件路径列表
        """
        if self.file_logger:
            self.file_logger.scan_start(directories, recursive)
        
        if order not in {"old2new", "new2old"}:
            raise ValidationError("order 参数必须是 'old2new' 或 'new2old'")

        if max_files is not None and max_files <= 0:
            raise ValidationError("max_files 必须为正整数")

        all_pdf_files = []
        
        for directory in directories:
            try:
                pdf_files = self._scan_single_directory(directory, recursive)
                all_pdf_files.extend(pdf_files)
            except Exception as e:
                raise FileSystemError(f"扫描目录 {directory} 失败: {e}")
        
        # 去重并排序
        unique_files = list(set(all_pdf_files))
        unique_files.sort()

        if order == "new2old":
            unique_files.reverse()

        if max_files is not None:
            unique_files = unique_files[:max_files]
        
        if self.file_logger:
            self.file_logger.scan_complete(len(unique_files), directories)
        
        return unique_files
    
    def _scan_single_directory(self, directory: str, recursive: bool) -> List[Path]:
        """扫描单个目录"""
        dir_path = Path(directory)
        
        if not dir_path.exists():
            raise FileSystemError(f"目录不存在: {directory}")
        
        if not dir_path.is_dir():
            raise FileSystemError(f"路径不是目录: {directory}")
        
        pdf_files = []
        
        if recursive:
            # 递归扫描所有子目录
            for file_path in dir_path.rglob("*"):
                if self._is_pdf_file(file_path):
                    pdf_files.append(file_path)
        else:
            # 只扫描当前目录
            for file_path in dir_path.iterdir():
                if self._is_pdf_file(file_path):
                    pdf_files.append(file_path)
        
        return pdf_files
    
    def _is_pdf_file(self, file_path: Path) -> bool:
        """检查文件是否为PDF文件"""
        if not file_path.is_file():
            return False
        
        # 检查文件扩展名
        if file_path.suffix.lower() not in self.PDF_EXTENSIONS:
            return False
        
        # 检查MIME类型
        mime_type, _ = mimetypes.guess_type(str(file_path))
        if mime_type and mime_type not in self.PDF_MIME_TYPES:
            return False
        
        # 检查文件是否可读
        if not file_path.exists() or not self._is_readable(file_path):
            return False
        
        return True
    
    def _is_readable(self, file_path: Path) -> bool:
        """检查文件是否可读"""
        try:
            with open(file_path, 'rb') as f:
                # 尝试读取前几个字节，检查是否为PDF文件
                header = f.read(8)
                return header.startswith(b'%PDF-')
        except (IOError, OSError, PermissionError):
            return False
    
    def filter_pdf_files(self, file_paths: List[str]) -> List[Path]:
        """
        从文件路径列表中过滤出PDF文件
        
        Args:
            file_paths: 文件路径列表
            
        Returns:
            过滤后的PDF文件路径列表
        """
        pdf_files = []
        
        for file_path_str in file_paths:
            file_path = Path(file_path_str)
            if self._is_pdf_file(file_path):
                pdf_files.append(file_path)
        
        return pdf_files
    
    def get_relative_path(self, file_path: Path, base_dir: str) -> str:
        """
        获取文件相对于基础目录的路径
        
        Args:
            file_path: 文件完整路径
            base_dir: 基础目录
            
        Returns:
            相对路径字符串
        """
        try:
            base_path = Path(base_dir).resolve()
            full_path = file_path.resolve()
            
            # 计算相对路径
            relative_path = full_path.relative_to(base_path)
            return str(relative_path)
        except ValueError:
            # 如果文件不在基础目录下，返回绝对路径
            return str(file_path.resolve())
    
    def calculate_file_stats(self, pdf_files: List[Path]) -> dict:
        """
        计算PDF文件统计信息
        
        Args:
            pdf_files: PDF文件路径列表
            
        Returns:
            统计信息字典
        """
        if not pdf_files:
            return {
                "total_files": 0,
                "total_size": 0,
                "average_size": 0,
                "largest_file": None,
                "smallest_file": None
            }
        
        total_size = 0
        file_sizes = []
        
        for file_path in pdf_files:
            try:
                size = file_path.stat().st_size
                total_size += size
                file_sizes.append((file_path, size))
            except (OSError, IOError):
                # 忽略无法访问的文件
                continue
        
        if not file_sizes:
            return {
                "total_files": len(pdf_files),
                "total_size": 0,
                "average_size": 0,
                "largest_file": None,
                "smallest_file": None
            }
        
        # 排序以找到最大和最小文件
        file_sizes.sort(key=lambda x: x[1])
        
        return {
            "total_files": len(pdf_files),
            "total_size": total_size,
            "average_size": total_size // len(file_sizes) if file_sizes else 0,
            "largest_file": {
                "path": str(file_sizes[-1][0]),
                "size": file_sizes[-1][1]
            },
            "smallest_file": {
                "path": str(file_sizes[0][0]),
                "size": file_sizes[0][1]
            }
        }
    
    def validate_directories(self, directories: List[str]) -> None:
        """
        验证目录列表
        
        Args:
            directories: 目录路径列表
            
        Raises:
            ValidationError: 当目录无效时
        """
        if not directories:
            raise ValidationError("目录列表不能为空")
        
        for directory in directories:
            dir_path = Path(directory)
            
            if not dir_path.exists():
                raise ValidationError(f"目录不存在: {directory}")
            
            if not dir_path.is_dir():
                raise ValidationError(f"路径不是目录: {directory}")
            
            # 检查目录是否可读
            if not self._is_directory_readable(dir_path):
                raise ValidationError(f"目录不可读: {directory}")
    
    def _is_directory_readable(self, dir_path: Path) -> bool:
        """检查目录是否可读"""
        try:
            # 尝试列出目录内容
            list(dir_path.iterdir())
            return True
        except (PermissionError, OSError):
            return False
    
    def get_directory_tree(self, directories: List[str], recursive: bool = False) -> dict:
        """
        获取目录树结构（用于调试和显示）
        
        Args:
            directories: 目录路径列表
            recursive: 是否递归显示子目录
            
        Returns:
            目录树字典
        """
        tree = {}
        
        for directory in directories:
            dir_path = Path(directory)
            tree[directory] = self._build_directory_tree(dir_path, recursive)
        
        return tree
    
    def _build_directory_tree(self, dir_path: Path, recursive: bool) -> dict:
        """构建单个目录的树结构"""
        tree = {
            "type": "directory",
            "path": str(dir_path),
            "pdf_files": [],
            "subdirectories": {}
        }
        
        try:
            for item in dir_path.iterdir():
                if item.is_file() and self._is_pdf_file(item):
                    tree["pdf_files"].append(str(item))
                elif item.is_dir() and recursive:
                    tree["subdirectories"][item.name] = self._build_directory_tree(item, recursive)
        except (PermissionError, OSError):
            # 忽略无法访问的目录
            pass
        
        return tree


def scan_pdf_files(directories: List[str], recursive: bool = False,
                  file_logger: FileLogger = None, order: str = "old2new",
                  max_files: Optional[int] = None) -> List[Path]:
    """
    便捷函数：扫描PDF文件
    
    Args:
        directories: 要扫描的目录列表
        recursive: 是否递归扫描
        file_logger: 文件日志记录器
        
    Returns:
        发现的PDF文件路径列表
    """
    scanner = PDFScanner(file_logger)
    scanner.validate_directories(directories)
    return scanner.scan_directories(directories, recursive, order, max_files)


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
