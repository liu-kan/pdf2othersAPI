"""
文件下载模块
"""

import os
import time
import shutil
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
import requests
from tqdm import tqdm

from config import ClientConfig
from path_manager import PathManager
from api_client import ConversionResult
from exceptions import DownloadError, NetworkError, FileSystemError
from logger import FileLogger


@dataclass
class DownloadTask:
    """下载任务"""
    url: str
    local_path: Path
    file_type: str
    expected_size: Optional[int] = None
    filename: Optional[str] = None  # 用于图片文件


class FileDownloader:
    """文件下载器"""
    
    def __init__(self, config: ClientConfig, path_manager: PathManager, 
                 file_logger: FileLogger = None):
        self.config = config
        self.path_manager = path_manager
        self.file_logger = file_logger
        self.session = self._create_session()
    
    def _create_session(self) -> requests.Session:
        """创建HTTP会话"""
        session = requests.Session()
        session.headers.update({
            "User-Agent": "PDF2others-Client/1.0.0",
            **self.config.get_api_headers()
        })
        
        # 设置连接池
        from requests.adapters import HTTPAdapter
        adapter = HTTPAdapter(pool_connections=self.config.concurrency, 
                            pool_maxsize=self.config.concurrency * 2)
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        
        return session
    
    def download_conversion_results(self, pdf_path: Path, source_base_dir: str,
                                  conversion_result: ConversionResult) -> Dict[str, List[Path]]:
        """
        下载转换结果的所有文件
        
        Args:
            pdf_path: 源PDF文件路径
            source_base_dir: 源PDF基础目录
            conversion_result: 转换结果
            
        Returns:
            下载的文件路径字典 {"md": [...], "txt": [...], "jpg": [...], "pdf": [...]}
        """
        downloaded_files = {"md": [], "txt": [], "jpg": [], "pdf": []}
        download_tasks = []
        
        # 准备下载任务
        if conversion_result.markdown_url and self.config.should_download_type("md"):
            local_path = self.path_manager.get_output_path(
                pdf_path, source_base_dir, conversion_result.file_hash,
                conversion_result.collision_id, "md"
            )
            download_tasks.append(DownloadTask(
                url=conversion_result.markdown_url,
                local_path=local_path,
                file_type="md",
                expected_size=conversion_result.markdown_size
            ))
        
        if conversion_result.txt_url and self.config.should_download_type("txt"):
            local_path = self.path_manager.get_output_path(
                pdf_path, source_base_dir, conversion_result.file_hash,
                conversion_result.collision_id, "txt"
            )
            download_tasks.append(DownloadTask(
                url=conversion_result.txt_url,
                local_path=local_path,
                file_type="txt",
                expected_size=conversion_result.txt_size
            ))
        
        # 处理图片文件
        if conversion_result.images and self.config.should_download_type("jpg"):
            for image_info in conversion_result.images:
                local_path = self.path_manager.get_output_path(
                    pdf_path, source_base_dir, conversion_result.file_hash,
                    conversion_result.collision_id, "jpg", image_info["filename"]
                )
                download_tasks.append(DownloadTask(
                    url=image_info["url"],
                    local_path=local_path,
                    file_type="jpg",
                    expected_size=image_info.get("size"),
                    filename=image_info["filename"]
                ))
        
        # 复制原PDF文件（如果需要）
        if self.config.should_download_type("pdf"):
            local_path = self.path_manager.get_output_path(
                pdf_path, source_base_dir, conversion_result.file_hash,
                conversion_result.collision_id, "pdf"
            )
            try:
                self._copy_pdf_file(pdf_path, local_path)
                downloaded_files["pdf"].append(local_path)
            except Exception as e:
                if self.file_logger:
                    self.file_logger.download_failed(str(pdf_path), str(local_path), str(e))
        
        # 执行下载任务
        for task in download_tasks:
            if self.config.dry_run:
                # 试运行模式，只记录不实际下载
                if self.file_logger:
                    self.file_logger.download_start(task.url, str(task.local_path))
                    self.file_logger.download_success(task.url, str(task.local_path), 0)
                downloaded_files[task.file_type].append(task.local_path)
            else:
                try:
                    self.download_file(task)
                    downloaded_files[task.file_type].append(task.local_path)
                except Exception as e:
                    if self.file_logger:
                        self.file_logger.download_failed(task.url, str(task.local_path), str(e))
                    # 继续下载其他文件，不中断整个过程
        
        return downloaded_files
    
    def download_file(self, task: DownloadTask) -> None:
        """
        下载单个文件
        
        Args:
            task: 下载任务
            
        Raises:
            DownloadError: 下载失败
            NetworkError: 网络错误
        """
        if self.file_logger:
            self.file_logger.download_start(task.url, str(task.local_path))
        
        # 确保目标目录存在
        self.path_manager.ensure_directory_exists(task.local_path.parent)
        
        # 检查文件是否已存在且大小匹配
        if self._should_skip_download(task):
            if self.file_logger:
                self.file_logger.download_success(task.url, str(task.local_path), 
                                                task.local_path.stat().st_size)
            return
        
        # 执行下载
        start_time = time.time()
        temp_path = task.local_path.with_suffix(task.local_path.suffix + '.tmp')
        
        try:
            # 检查是否支持断点续传
            resume_pos = 0
            if temp_path.exists():
                resume_pos = temp_path.stat().st_size
                if task.expected_size and resume_pos >= task.expected_size:
                    # 临时文件已经完整，直接重命名
                    temp_path.rename(task.local_path)
                    if self.file_logger:
                        self.file_logger.download_success(task.url, str(task.local_path), 
                                                        task.local_path.stat().st_size)
                    return
            
            # 设置请求头（支持断点续传）
            headers = {}
            if resume_pos > 0:
                headers['Range'] = f'bytes={resume_pos}-'
            
            # 发送下载请求
            response = self.session.get(
                task.url,
                headers=headers,
                stream=True,
                timeout=self.config.timeout
            )
            
            if response.status_code not in [200, 206]:
                raise DownloadError(f"下载失败，HTTP状态码: {response.status_code}")
            
            # 获取文件总大小
            content_length = response.headers.get('content-length')
            if content_length:
                total_size = int(content_length)
                if resume_pos > 0:
                    total_size += resume_pos
            else:
                total_size = task.expected_size or 0
            
            # 下载文件
            mode = 'ab' if resume_pos > 0 else 'wb'
            downloaded_size = resume_pos
            
            with open(temp_path, mode) as f:
                # 创建进度条（如果不是静默模式）
                progress_bar = None
                if not self.config.quiet and total_size > 0:
                    progress_bar = tqdm(
                        total=total_size,
                        initial=resume_pos,
                        unit='B',
                        unit_scale=True,
                        desc=f"下载 {task.local_path.name}"
                    )
                
                try:
                    for chunk in response.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                            downloaded_size += len(chunk)
                            if progress_bar:
                                progress_bar.update(len(chunk))
                finally:
                    if progress_bar:
                        progress_bar.close()
            
            # 验证下载完整性
            if not self._verify_download(task, temp_path, downloaded_size):
                raise DownloadError(f"下载文件不完整: {task.local_path}")
            
            # 移动临时文件到最终位置
            if task.local_path.exists():
                task.local_path.unlink()  # 删除已存在的文件
            temp_path.rename(task.local_path)
            
            download_time = time.time() - start_time
            if self.file_logger:
                self.file_logger.download_success(task.url, str(task.local_path), downloaded_size)
            
        except requests.exceptions.Timeout:
            raise NetworkError(f"下载超时: {task.url}")
        except requests.exceptions.ConnectionError as e:
            raise NetworkError(f"连接错误: {e}")
        except requests.exceptions.RequestException as e:
            raise NetworkError(f"请求异常: {e}")
        except IOError as e:
            raise FileSystemError(f"文件系统错误: {e}")
        finally:
            # 清理临时文件
            if temp_path.exists() and task.local_path.exists():
                try:
                    temp_path.unlink()
                except OSError:
                    pass
    
    def _should_skip_download(self, task: DownloadTask) -> bool:
        """检查是否应该跳过下载"""
        if not task.local_path.exists():
            return False
        
        # 检查文件大小
        if task.expected_size:
            actual_size = task.local_path.stat().st_size
            if actual_size != task.expected_size:
                return False
        
        # 如果是强制模式，不跳过
        if self.config.force:
            return False
        
        return True
    
    def _verify_download(self, task: DownloadTask, file_path: Path, 
                        downloaded_size: int) -> bool:
        """验证下载文件的完整性"""
        if not file_path.exists():
            return False
        
        actual_size = file_path.stat().st_size
        
        # 检查文件大小
        if task.expected_size and actual_size != task.expected_size:
            return False
        
        if downloaded_size != actual_size:
            return False
        
        return True
    
    def _copy_pdf_file(self, source_path: Path, target_path: Path) -> None:
        """复制PDF文件到输出目录"""
        if self.file_logger:
            self.file_logger.download_start(str(source_path), str(target_path))
        
        try:
            # 确保目标目录存在
            self.path_manager.ensure_directory_exists(target_path.parent)
            
            # 检查是否需要复制
            if target_path.exists() and not self.config.force:
                # 比较文件大小和修改时间
                source_stat = source_path.stat()
                target_stat = target_path.stat()
                
                if (source_stat.st_size == target_stat.st_size and 
                    source_stat.st_mtime <= target_stat.st_mtime):
                    if self.file_logger:
                        self.file_logger.download_success(str(source_path), str(target_path), 
                                                        target_stat.st_size)
                    return
            
            # 复制文件
            shutil.copy2(source_path, target_path)
            
            if self.file_logger:
                self.file_logger.download_success(str(source_path), str(target_path), 
                                                target_path.stat().st_size)
        
        except (OSError, IOError) as e:
            raise FileSystemError(f"复制PDF文件失败: {e}")
    
    def download_batch(self, tasks: List[DownloadTask]) -> List[Path]:
        """
        批量下载文件
        
        Args:
            tasks: 下载任务列表
            
        Returns:
            成功下载的文件路径列表
        """
        successful_downloads = []
        
        for task in tasks:
            try:
                if not self.config.dry_run:
                    self.download_file(task)
                successful_downloads.append(task.local_path)
            except Exception as e:
                if self.file_logger:
                    self.file_logger.download_failed(task.url, str(task.local_path), str(e))
                # 继续处理其他下载任务
        
        return successful_downloads
    
    def cleanup_failed_downloads(self, base_path: Path) -> int:
        """
        清理失败的下载文件（.tmp文件）
        
        Args:
            base_path: 基础路径
            
        Returns:
            清理的文件数量
        """
        cleaned_count = 0
        
        try:
            for temp_file in base_path.rglob("*.tmp"):
                if temp_file.is_file():
                    try:
                        temp_file.unlink()
                        cleaned_count += 1
                    except OSError:
                        pass
        except Exception:
            pass
        
        return cleaned_count
    
    def get_download_progress(self, total_tasks: int, completed_tasks: int) -> dict:
        """
        获取下载进度信息
        
        Args:
            total_tasks: 总任务数
            completed_tasks: 已完成任务数
            
        Returns:
            进度信息字典
        """
        if total_tasks == 0:
            return {"progress": 0.0, "completed": 0, "total": 0, "remaining": 0}
        
        progress = completed_tasks / total_tasks
        remaining = total_tasks - completed_tasks
        
        return {
            "progress": progress,
            "completed": completed_tasks,
            "total": total_tasks,
            "remaining": remaining,
            "percentage": round(progress * 100, 1)
        }
    
    def close(self):
        """关闭下载器，清理资源"""
        if self.session:
            self.session.close()
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


def create_downloader(config: ClientConfig, path_manager: PathManager, 
                     file_logger: FileLogger = None) -> FileDownloader:
    """
    创建文件下载器实例
    
    Args:
        config: 客户端配置
        path_manager: 路径管理器
        file_logger: 文件日志记录器
        
    Returns:
        文件下载器实例
    """
    return FileDownloader(config, path_manager, file_logger)


def calculate_download_eta(downloaded_size: int, total_size: int, 
                          elapsed_time: float) -> Optional[float]:
    """
    计算下载预计剩余时间
    
    Args:
        downloaded_size: 已下载大小
        total_size: 总大小
        elapsed_time: 已用时间
        
    Returns:
        预计剩余时间（秒），如果无法计算返回None
    """
    if downloaded_size <= 0 or total_size <= 0 or elapsed_time <= 0:
        return None
    
    if downloaded_size >= total_size:
        return 0.0
    
    download_speed = downloaded_size / elapsed_time
    remaining_size = total_size - downloaded_size
    eta = remaining_size / download_speed
    
    return eta